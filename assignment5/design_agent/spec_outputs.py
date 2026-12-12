# -*- coding: utf-8 -*-
"""Teacher-specified Design Agent outputs derived from HLD/LLD + modelling/requirements messages.

Expected outputs:
  1. Data Description — type, format, null / not-null, required / optional
  2. Detailed Use Cases — name, input parameters, output, logic
  3. Component Diagram extras — message and interface between connected components
  4. Database tables and constraints — connections, integrity, SQL
  5. User Interfaces — one screen per primary use case
"""
from __future__ import annotations

from design_agent.naming import pascal, snake


def _sql_type_family(sql_type: str) -> str:
    t = sql_type.upper()
    if t.startswith("VARCHAR") or t in {"TEXT", "CHAR"}:
        return "string"
    if t in {"INT", "INTEGER", "BIGINT", "SMALLINT"}:
        return "integer"
    if t in {"BOOLEAN", "BOOL"}:
        return "boolean"
    return sql_type


def _format_of(col: dict, ranges: dict, value_sets: dict, enums: dict, table_map: dict, table: str) -> str:
    name, sql_type = col["name"], col["type"]
    if name in ranges:
        lo, hi = ranges[name]
        return f"integer {lo}–{hi}"
    snake_sets = {snake(k): v for k, v in value_sets.items()}
    if name in snake_sets:
        return "enum {" + ", ".join(snake_sets[name]) + "}"
    info = table_map.get(table, {})
    if info.get("kind") == "lookup" and not col.get("pk"):
        enum = enums.get(info.get("class") or "")
        if enum:
            return "enum {" + ", ".join(enum["literals"]) + "}"
    if sql_type.upper().startswith("VARCHAR"):
        width = sql_type[sql_type.find("(") + 1: sql_type.find(")")] if "(" in sql_type else ""
        return f"string, max {width} characters" if width else "string"
    if sql_type.upper() == "TEXT":
        return "free-text string"
    if sql_type.upper() in {"INT", "INTEGER"}:
        return "integer"
    return sql_type


def _nullability(col: dict) -> str:
    if col.get("pk") or not col.get("nullable", True):
        return "NOT NULL"
    return "NULL"


def _required(col: dict) -> str:
    if col.get("pk"):
        return "Required (identifier)"
    if not col.get("nullable", True):
        return "Required"
    return "Optional"


def _origin(col: dict, table: str, table_map: dict, fks: list[dict], extra_names: set[str]) -> str:
    if table in extra_names:
        return "Added by Design Agent (not in modelling ERD)"
    if any(fk["column"] == col["name"] for fk in fks):
        fk = next(fk for fk in fks if fk["column"] == col["name"])
        return f"Foreign key → {fk['ref_table']}.{fk['ref_column']}"
    kind = table_map.get(table, {}).get("kind", "entity")
    if kind == "lookup":
        return "Closed enumeration (NFR-04)"
    if kind == "junction":
        return "Association (many-to-many)"
    if kind == "subtype":
        return "Joined-subclass extra column"
    if col.get("unique"):
        return "Unique business identifier (NFR-01)"
    return "Persistent attribute"


def data_description(erd: dict, table_map: dict, enums: dict, ranges: dict, value_sets: dict,
                     extra_entities: list[dict] | None = None) -> list[dict]:
    extra_names = {e["name"] for e in (extra_entities or [])}
    rows = []
    for t in erd["entities"]:
        fks = t.get("foreign_keys", [])
        for c in t["columns"]:
            rows.append({
                "table": t["name"],
                "column": c["name"],
                "type": c["type"],
                "format": _format_of(c, ranges, value_sets, enums, table_map, t["name"]),
                "null": _nullability(c),
                "required": _required(c),
                "origin": _origin(c, t["name"], table_map, fks, extra_names),
            })
    return rows


def detailed_use_cases(lld: dict, hld: dict) -> list[dict]:
    """One detailed use-case specification per modelled use case (not support/get/delete helpers)."""
    api = {e["operation"]: e for e in lld["api"]}
    candidates: dict[str, tuple[dict, dict, dict | None]] = {}
    for svc in lld["services"]:
        for op in svc["operations"]:
            uc = op.get("use_case") or ""
            if uc.startswith("("):
                continue
            if op["name"] == "validate_proposed_link":
                continue
            ep = api.get(f"{svc['name']}.{op['name']}")
            prev = candidates.get(uc)
            if prev is None:
                candidates[uc] = (svc, op, ep)
            elif ep and prev[2] is None:
                candidates[uc] = (svc, op, ep)
    out = []
    for uc_name, (svc, op, ep) in candidates.items():
            params = [
                {
                    "name": p["name"],
                    "type": p["type"],
                    "required": "Optional" if p["optional"] else "Required",
                    "note": p.get("note") or ("authenticated Stakeholder" if p["name"] == "actor_id" else ""),
                }
                for p in op["params"]
            ]
            logic = [f"{actor} → {target}: {msg}" for actor, target, msg in op["steps"]]
            if op.get("preconditions"):
                logic = [f"Pre: {p}" for p in op["preconditions"]] + logic
            if op.get("postconditions"):
                logic = logic + [f"Post: {p}" for p in op["postconditions"]]
            owning = op.get("owning_class") or ""
            class_op = op.get("class_operation") or (f"{owning}.{op['name']}" if owning else "")
            out.append({
                "name": uc_name,
                "operation": op["name"],
                "owning_class": owning,
                "class_operation": class_op,
                "component": svc["component"],
                "service": svc["name"],
                "actor": "Stakeholder",
                "requirements": op["requirements"],
                "inputs": params,
                "output": op["returns"],
                "errors": op["errors"],
                "logic": logic,
                "endpoint": f"{ep['method']} {ep['path']}" if ep else "internal (not exposed as REST)",
                "screen": _screen_name(uc_name),
            })
    return out


def _screen_name(use_case: str) -> str:
    return use_case + " screen"


def component_contracts(hld: dict, lld: dict) -> list[dict]:
    """Interface + message between every pair of connected components."""
    by_comp = {c["name"]: c for c in hld["components"]}
    service_of = {s["component"]: s["name"] for s in lld["services"]}
    contracts = []
    for d in hld["dependencies"]:
        src, dst = d["from"], d["to"]
        dst_if = by_comp[dst]["interface"]
        dst_svc = service_of.get(dst, pascal(dst) + "Service")
        ops = []
        src_svc = next((s for s in lld["services"] if s["component"] == src), None)
        if src_svc:
            for op in src_svc["operations"]:
                for _, target, msg in op["steps"]:
                    if target == dst_svc or target.startswith(dst_svc):
                        ops.append(f"{op['name']} calls {target}.{msg}")
        if not ops and "Validate" in "; ".join(d["reasons"]):
            ops = [f"{service_of.get(src)} calls {dst_svc}.validate_traceability_link(source, target, kind)"]
        if not ops:
            ops = [f"{service_of.get(src)} uses {dst_if} (read/repository access)"]
        contracts.append({
            "from": src,
            "to": dst,
            "interface": dst_if,
            "message": "; ".join(dict.fromkeys(ops)),
            "protocol": "in-process service call (same application process)",
            "reasons": d["reasons"],
        })
    contracts.append({
        "from": "Presentation (REST API)",
        "to": "each application component",
        "interface": "IQueryAndImpactAnalysis, IRuleAndValidationEngine, ITraceabilityManagement, "
                     "IArtifactManagement, IStakeholderManagement",
        "message": "HTTPS JSON request mapped to the matching service operation (see REST table)",
        "protocol": "HTTPS / JSON",
        "reasons": ["Web UI and REST controllers translate HTTP into service calls; they hold no business rules."],
    })
    return contracts


def table_constraints(erd: dict, table_map: dict, ranges: dict, value_sets: dict) -> list[dict]:
    rows = []
    by_name = {t["name"]: t for t in erd["entities"]}
    for t in erd["entities"]:
        pk = [c["name"] for c in t["columns"] if c.get("pk")]
        unique = [c["name"] for c in t["columns"] if c.get("unique") and not c.get("pk")]
        checks = []
        for c in t["columns"]:
            if c["name"] in ranges:
                lo, hi = ranges[c["name"]]
                checks.append(f"{c['name']} BETWEEN {lo} AND {hi}")
            if c["name"] in {snake(k) for k in value_sets}:
                key = next(k for k in value_sets if snake(k) == c["name"])
                allowed = ", ".join(value_sets[key])
                checks.append(f"{c['name']} IN ({allowed})")
        fks = []
        for fk in t.get("foreign_keys", []):
            parent_pk = [c["name"] for c in by_name[fk["ref_table"]]["columns"] if c.get("pk")]
            on_delete = fk.get("on_delete") or ("CASCADE" if pk == [fk["column"]] else "RESTRICT")
            fks.append({
                "column": fk["column"],
                "references": f"{fk['ref_table']}.{fk['ref_column']}",
                "on_delete": on_delete,
                "integrity": "subtype / owned history follows the parent"
                if on_delete == "CASCADE"
                else "referenced row cannot be deleted while this row exists (FR-16, NFR-02)",
            })
        rows.append({
            "table": t["name"],
            "kind": table_map.get(t["name"], {}).get("kind", "entity"),
            "primary_key": ", ".join(pk),
            "unique": ", ".join(unique) or "—",
            "checks": "; ".join(checks) or "—",
            "foreign_keys": fks,
            "not_null": [c["name"] for c in t["columns"] if c.get("pk") or not c.get("nullable", True)],
        })
    return rows


SCREEN_KIND = {
    "register": "form",
    "create": "form",
    "attach": "form",
    "configure": "form",
    "manage": "list+form",
    "update": "form",
    "validate": "dialog",
    "query": "search",
    "set": "form",
    "associate": "picker",
}


def user_interfaces(detailed: list[dict], lld: dict) -> list[dict]:
    screens, seen = [], set()
    for uc in detailed:
        if uc["name"] in seen:
            continue
        seen.add(uc["name"])
        verb = uc["name"].split()[0].lower()
        fields = [
            {
                "control": "hidden" if p["name"] == "actor_id" else ("select" if p["type"][:1].isupper() else "text"),
                "field": p["name"],
                "label": p["name"].replace("_", " ").title(),
                "required": p["required"],
                "type": p["type"],
            }
            for p in uc["inputs"]
            if p["name"] != "actor_id"
        ]
        screens.append({
            "screen": uc["screen"],
            "use_case": uc["name"],
            "actor": uc["actor"],
            "kind": SCREEN_KIND.get(verb, "form"),
            "component": uc["component"],
            "endpoint": uc["endpoint"],
            "fields": fields,
            "primary_action": verb.title() if verb != "query" else "Search",
            "success": f"Show {uc['output']}" if uc["output"] != "None" else "Confirm and close",
            "errors": uc["errors"],
        })
    screens.append({
        "screen": "Main navigation",
        "use_case": "—",
        "actor": "Stakeholder",
        "kind": "shell",
        "component": "Presentation",
        "endpoint": "GET /",
        "fields": [],
        "primary_action": "Open a use-case screen",
        "success": "The selected screen is shown",
        "errors": ["AuthorizationError"],
    })
    return screens


def build_spec_outputs(req_msg: dict, model_msg: dict, hld: dict, lld: dict, erd: dict) -> dict:
    enums = {e["name"]: e for e in lld["enumerations"]}
    table_map = hld["_analysis"]["table_map"]
    data = data_description(erd, table_map, enums, lld["ranges"], lld["value_sets"], lld.get("extra_entities"))
    detailed = detailed_use_cases(lld, hld)
    return {
        "data_description": data,
        "detailed_use_cases": detailed,
        "component_contracts": component_contracts(hld, lld),
        "table_constraints": table_constraints(erd, table_map, lld["ranges"], lld["value_sets"]),
        "user_interfaces": user_interfaces(detailed, lld),
    }
