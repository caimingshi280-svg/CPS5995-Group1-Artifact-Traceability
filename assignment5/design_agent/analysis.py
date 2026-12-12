# -*- coding: utf-8 -*-
"""Model analysis: map use cases, classes, and tables onto design components."""
from __future__ import annotations

import re

from design_agent.naming import mentions, norm_tokens, singular, snake

SHARED = "Shared Domain Kernel"

# Components are discovered by matching use-case names; order matters because
# "Query Artifact Impact" must not fall into Artifact Management.
COMPONENT_RULES = [
    ("Query & Impact Analysis",
     "Read-only search over artifacts and the trace links that start or end at them.",
     ["Query", "Impact"]),
    ("Rule & Validation Engine",
     "Stores traceability rules and decides whether a proposed link is permitted.",
     ["Validate", "Rule"]),
    ("Traceability Management",
     "Creates trace links, changes their status, and records the evidence behind them.",
     ["Traceability Link", "Trace Evidence", "Trace Status"]),
    ("Artifact Management",
     "Registers and classifies artifacts, records versions, and keeps requirement-specific data.",
     ["Artifact", "Version", "Requirement"]),
    ("Stakeholder Management",
     "Maintains the stakeholder records used for authorship and authorization.",
     ["Stakeholder"]),
]

OWNING_VERBS = {"register", "create", "attach", "configure", "manage"}


def verb_of(use_case_name: str) -> str:
    return use_case_name.split()[0].lower()


def resolve_classes(use_case_name: str, classes: list[dict]) -> dict:
    """Find which classes a use-case name refers to, in order of appearance."""
    uc = norm_tokens(use_case_name)
    full = []
    for c in classes:
        ct = norm_tokens(c["name"])
        if all(t in uc for t in ct):
            full.append((max(uc.index(t) for t in ct), c["name"]))
    full.sort()
    explained = {t for _, n in full for t in norm_tokens(n)}
    rest = [t for t in uc[1:] if t not in explained]
    partial, by_attr = [], []
    for c in classes:
        if c["name"] in {n for _, n in full}:
            continue
        hits = [uc.index(t) for t in norm_tokens(c["name"]) if t in rest]
        if hits:
            partial.append((min(hits), c["name"]))
        if any(singular(a["name"]) in rest for a in c.get("attributes", [])):
            by_attr.append(c["name"])
    partial.sort()
    return {"full": [n for _, n in full], "partial": [n for _, n in partial], "by_attribute": by_attr}


def main_classes(use_case_name: str, classes: list[dict]) -> list[str]:
    r = resolve_classes(use_case_name, classes)
    if verb_of(use_case_name) == "associate":
        ordered = sorted(
            [(norm_tokens(use_case_name).index(norm_tokens(n)[0]), n) for n in r["partial"] + r["full"]]
        )
        return [n for _, n in ordered]
    if r["full"]:
        return [r["full"][-1]]
    if r["by_attribute"]:
        return [r["by_attribute"][0]]
    return r["partial"][:1]


def assign_use_cases(use_cases: list[dict]) -> dict[str, str]:
    result = {}
    for uc in use_cases:
        for comp, _resp, keys in COMPONENT_RULES:
            if any(k.lower() in uc["name"].lower() for k in keys):
                result[uc["name"]] = comp
                break
        else:
            result[uc["name"]] = "Unassigned"
    return result


def assign_classes(use_cases, uc_comp, classes, generalizations) -> dict[str, str]:
    owner: dict[str, str] = {}
    for uc in use_cases:
        if verb_of(uc["name"]) in OWNING_VERBS:
            for cls in main_classes(uc["name"], classes):
                owner.setdefault(cls, uc_comp[uc["name"]])
    for g in generalizations:
        if g["parent"] in owner:
            owner.setdefault(g["child"], owner[g["parent"]])
    for c in classes:
        owner.setdefault(c["name"], SHARED)
    return owner


def map_tables(class_model: dict, erd: dict) -> dict[str, dict]:
    """Object/relational mapping: which class (if any) each table stores."""
    classes = class_model["classes"]
    enums = {snake(e["name"]): e["name"] for e in class_model["enumerations"]}
    by_snake = {snake(c["name"]): c["name"] for c in classes}
    parents = {g["child"]: g["parent"] for g in class_model["generalizations"]}
    composites = {
        a["target"]: a["source"]
        for a in class_model["associations"]
        if a.get("source_mult") == "1" and a.get("target_mult") == "*"
    }
    result = {}
    for t in erd["entities"]:
        name = t["name"]
        if name in enums:
            result[name] = {"class": enums[name], "kind": "lookup"}
            continue
        if name in by_snake:
            result[name] = {"class": by_snake[name], "kind": "entity"}
            continue
        if name.endswith("_junction"):
            ref = t["foreign_keys"][0]["ref_table"]
            result[name] = {"class": None, "kind": "junction", "owner_table": ref}
            continue
        found = None
        for cls, parent in parents.items():
            if name == f"{snake(parent)}_{snake(cls).split('_')[0]}":
                found = (cls, "subtype")
        for part, whole in composites.items():
            if name == f"{snake(whole)}_{snake(part)}":
                found = (part, "entity")
        result[name] = {"class": found[0], "kind": found[1]} if found else {"class": None, "kind": "unmapped"}
    for name, info in result.items():
        if info["kind"] == "junction":
            info["class"] = result[info["owner_table"]]["class"]
    return result


def table_components(table_map: dict, owner: dict) -> dict[str, str]:
    return {
        t: SHARED if info["kind"] == "lookup" else owner.get(info["class"], "Unassigned")
        for t, info in table_map.items()
    }


def dependencies(components, uc_comp, use_cases, requirements, owner, table_comp, relationships, actors):
    """Component dependencies from foreign keys, read paths, and validate/create pairs."""
    deps: dict[tuple[str, str], list[str]] = {}

    def add(src, dst, reason):
        if src != dst and SHARED not in (src, dst) and "Unassigned" not in (src, dst):
            deps.setdefault((src, dst), [])
            if reason not in deps[(src, dst)]:
                deps[(src, dst)].append(reason)

    for r in relationships:
        add(table_comp[r["child"]], table_comp[r["parent"]],
            f"FK {r['child']}.{r['fk_column']} -> {r['parent']}")

    req_text = {r["id"]: r["text"] for r in requirements}
    table_owners = set(table_comp.values())
    for uc in use_cases:
        comp = uc_comp[uc["name"]]
        if comp in table_owners:
            continue
        text = " ".join(req_text.get(fr, "") for fr in uc["related_fr"])
        for cls, cls_owner in owner.items():
            if cls not in actors and mentions(text, cls):
                add(comp, cls_owner, f"{uc['name']} reads {cls} ({', '.join(uc['related_fr'])})")

    names = {uc["name"]: uc for uc in use_cases}
    for uc in use_cases:
        if verb_of(uc["name"]) == "validate":
            noun = uc["name"].split(" ", 1)[1]
            creator = names.get(f"Create {noun}")
            if creator:
                add(uc_comp[creator["name"]], uc_comp[uc["name"]],
                    f"Create {noun} must pass Validate {noun} before saving ({', '.join(uc['related_fr'])})")
    return [{"from": s, "to": d, "reasons": r} for (s, d), r in sorted(deps.items())]


def range_constraints(requirements: list[dict]) -> dict[str, tuple[int, int]]:
    """Numeric ranges written as 'field (lo-hi)' or 'field (four digits)' in requirement text."""
    ranges: dict[str, tuple[int, int]] = {}
    for r in requirements:
        for field, lo, hi in re.findall(r"\b(\w+) \((\d+)[-\u2013](\d+)\)", r["text"]):
            ranges[field] = (int(lo), int(hi))
        for field in re.findall(r"\b(\w+) \(four digits\)", r["text"]):
            ranges[field] = (1000, 9999)
    return ranges


def value_sets(requirements: list[dict]) -> dict[str, list[str]]:
    """Closed value sets written as '<attr> ... selected from {A, B}' for non-enum attributes."""
    sets = {}
    for r in requirements:
        m = re.search(r"\bstore a (\w+) .*?selected from \{([^}]+)\}", r["text"])
        if m:
            sets[m.group(1)] = [v.strip() for v in m.group(2).split(",")]
    return sets


def initial_values(requirements: list[dict]) -> dict[str, str]:
    """'an initial TraceStatus of PROPOSED' -> {'TraceStatus': 'PROPOSED'}."""
    out = {}
    for r in requirements:
        for enum, lit in re.findall(r"initial (\w+) of ([A-Z_]+)", r["text"]):
            out[enum] = lit
    return out
