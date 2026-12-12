# -*- coding: utf-8 -*-
"""High-level design: architecture style, components, dependencies, deployment, cross-cutting."""
from __future__ import annotations

from design_agent import analysis as A
from design_agent.naming import pascal

# Requirements that no use case covers are realised as cross-cutting mechanisms.
CROSS_CUTTING_RULES = [
    ("persist", "Persistence", "Relational schema with primary and foreign keys; one repository per stored class.",
     "schema.sql, repository interfaces"),
    ("reject deletion", "Referential integrity", "Foreign keys use ON DELETE RESTRICT; services check references before delete.",
     "delete_* operations, ReferencedEntityError"),
    ("uniqueness", "Identifier uniqueness", "Primary keys and UNIQUE constraints; services raise DuplicateIdError.",
     "schema.sql PK/UNIQUE"),
    ("foreign-key", "Referential integrity", "Foreign keys enforced by the database; services raise NotFoundError first.",
     "schema.sql FOREIGN KEY"),
    ("Stakeholder identity", "Accountability", "created_by columns are NOT NULL; every mutating call carries actor_id.",
     "actor_id parameter, NOT NULL columns"),
    ("enumeration", "Closed value sets", "Enumerations stored as seeded lookup tables and Python Enum types.",
     "lookup seed rows, Enum classes"),
]

LAYERS = [
    ("Presentation", "Web UI and REST API controllers. Translate HTTP requests into service calls; no business rules."),
    ("Application", "One service per component. Implements use cases, authorization, and transaction boundaries."),
    ("Domain", "Entities, value objects, enumerations, and the rule-evaluation logic (isLinkValid)."),
    ("Infrastructure", "Repositories, the relational database, and resolution of external locationURI references."),
]

DEPLOYMENT = [
    {"node": "Client Workstation", "hosts": ["Web browser (single-page UI)"],
     "connects_to": "Application Server over HTTPS (JSON REST)"},
    {"node": "Application Server", "hosts": ["REST API (FastAPI, Python 3.11)", "Application services", "Domain layer", "Repositories (SQLAlchemy)"],
     "connects_to": "Database Server over TCP/5432"},
    {"node": "Database Server", "hosts": ["PostgreSQL 15 — traceability schema"], "connects_to": "—"},
    {"node": "External Artifact Stores", "hosts": ["Git repositories, document server, Papyrus model files"],
     "connects_to": "Referenced only by locationURI; the system never edits their content"},
]

TECHNOLOGY = [
    ("Language / runtime", "Python 3.11", "Same runtime as the agent pipeline; strong typing via dataclasses and Enum."),
    ("Web framework", "FastAPI", "Generates the OpenAPI contract from typed request models."),
    ("Persistence", "PostgreSQL 15 + SQLAlchemy", "Relational design with 19 tables, composite keys, and FK enforcement."),
    ("Authentication", "Token issued by the organisation identity provider", "The SRS requires an authorized Stakeholder but does not define login."),
    ("Diagrams", "PlantUML", "Design diagrams are regenerated from the design specification on every run."),
]


def build_hld(req_msg: dict, model_msg: dict) -> dict:
    requirements = req_msg["requirements"]
    use_cases = model_msg["use_case_model"]["use_cases"]
    actors = model_msg["use_case_model"]["actors"]
    class_model = model_msg["class_model"]
    erd = model_msg["erd_model"]

    uc_comp = A.assign_use_cases(use_cases)
    owner = A.assign_classes(use_cases, uc_comp, class_model["classes"], class_model["generalizations"])
    table_map = A.map_tables(class_model, erd)
    table_comp = A.table_components(table_map, owner)

    components = []
    for name, resp, _keys in A.COMPONENT_RULES:
        ucs = [uc for uc in use_cases if uc_comp[uc["name"]] == name]
        if not ucs:
            continue
        components.append({
            "name": name,
            "responsibility": resp,
            "interface": f"I{pascal(name.replace('&', 'and'))}",
            "use_cases": [uc["name"] for uc in ucs],
            "requirements": sorted({fr for uc in ucs for fr in uc["related_fr"]}),
            "classes": sorted(c for c, o in owner.items() if o == name),
            "tables": sorted(t for t, o in table_comp.items() if o == name),
        })
    shared = {
        "classes": sorted(c for c, o in owner.items() if o == A.SHARED),
        "enumerations": [e["name"] for e in class_model["enumerations"]],
        "tables": sorted(t for t, o in table_comp.items() if o == A.SHARED),
    }

    deps = A.dependencies(components, uc_comp, use_cases, requirements, owner, table_comp,
                          erd["relationships"], actors)

    uncovered = model_msg["coverage"]["functional_not_in_use_cases"] + model_msg["coverage"]["quality_requirements"]
    req_text = {r["id"]: r["text"] for r in requirements}
    cross = []
    for rid in uncovered:
        for key, concern, mechanism, lld in CROSS_CUTTING_RULES:
            if key.lower() in req_text[rid].lower():
                cross.append({"requirement": rid, "concern": concern, "mechanism": mechanism, "lld_element": lld})
                break
        else:
            cross.append({"requirement": rid, "concern": "Unresolved", "mechanism": "No design rule matched", "lld_element": "—"})

    trace = []
    for r in requirements:
        ucs = [uc["name"] for uc in use_cases if r["id"] in uc["related_fr"]]
        comps = sorted({uc_comp[u] for u in ucs}) or sorted({c["concern"] for c in cross if c["requirement"] == r["id"]})
        trace.append({"requirement": r["id"], "use_cases": ucs, "realised_by": comps})

    n_fk = len(erd["relationships"])
    style = {
        "name": "Layered architecture with component-based application layer",
        "rationale": (
            f"The models contain {len(use_cases)} use cases for {len(actors)} actor type(s), "
            f"{len(class_model['classes'])} classes, and {len(erd['entities'])} tables joined by {n_fk} foreign keys. "
            f"The use cases fall into {len(components)} cohesive groups, so each group becomes an application component; "
            "the heavy relational structure favours a dedicated infrastructure layer behind repository interfaces."
        ),
    }
    return {
        "architecture_style": style,
        "layers": [{"name": n, "responsibility": r} for n, r in LAYERS],
        "components": components,
        "shared_kernel": shared,
        "dependencies": deps,
        "deployment": DEPLOYMENT,
        "technology": [{"concern": c, "choice": t, "reason": r} for c, t, r in TECHNOLOGY],
        "cross_cutting": cross,
        "traceability": trace,
        "_analysis": {"uc_comp": uc_comp, "owner": owner, "table_map": table_map, "table_comp": table_comp},
    }
