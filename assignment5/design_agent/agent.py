# -*- coding: utf-8 -*-
"""AI Design Agent — consume the requirements and modelling topics, produce HLD and LLD."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from channel.bus import (
    DESIGN,
    ROOT as PROJECT_ROOT,
    TOOLS_BIN,
    TOPIC_DESIGN,
    TOPIC_MODELLING,
    TOPIC_REQUIREMENTS,
    consume,
    log,
    publish,
)
from design_agent import codegen, diagrams, docs, sql
from design_agent.hld import build_hld
from design_agent.lld import build_lld
from design_agent.naming import snake
from design_agent.spec_outputs import build_spec_outputs


def _rel(p: Path) -> str:
    return p.resolve().relative_to(PROJECT_ROOT).as_posix()


class DesignAgent:
    name = "design_agent"

    def run(self) -> dict:
        req = consume(TOPIC_REQUIREMENTS, self.name, expected_sender="requirements_agent")
        model = consume(TOPIC_MODELLING, self.name, expected_sender="modelling_agent")
        if model["source_message_id"] != req["message_id"]:
            raise RuntimeError(
                f"Modelling message was built from {model['source_message_id']}, "
                f"but the latest requirements message is {req['message_id']}. Re-run the Modelling Agent."
            )
        log(self.name, f"inputs consistent: modelling message built from {req['message_id']}")
        project = req["project"]
        DESIGN.mkdir(parents=True, exist_ok=True)

        hld = build_hld(req, model)
        log(self.name, f"HLD: {len(hld['components'])} components, {len(hld['dependencies'])} dependencies, "
                       f"{len(hld['cross_cutting'])} cross-cutting requirements")

        lld = build_lld(req, model, hld)
        n_ops = sum(len(s["operations"]) for s in lld["services"])

        enums = {e["name"]: e for e in lld["enumerations"]}
        table_map = hld["_analysis"]["table_map"]
        for e in lld["extra_entities"]:
            comp = next(c for c in hld["components"] if c["name"] == e["component"])
            comp["tables"] = sorted(comp["tables"] + [e["name"]])
            cls = next(r["class"] for r in lld["orm_mapping"] if r["table"] == e["name"])
            comp["classes"] = sorted(comp["classes"] + [cls])
        erd = {**model["erd_model"], "entities": model["erd_model"]["entities"] + lld["extra_entities"]}
        ddl = sql.build_ddl(erd, table_map, enums, lld["ranges"], lld["value_sets"],
                            {tuple(c) for c in lld["dropped_columns"]})
        (DESIGN / "schema.sql").write_text(ddl, encoding="utf-8")

        parents = {c["name"]: c["parent"] for c in lld["domain"]}
        delete_ops = {o["name"] for s in lld["services"] for o in s["operations"] if o["name"].startswith("delete_")}
        own_junctions: dict[str, list[str]] = {}
        for t, info in table_map.items():
            if info["kind"] != "junction" or not info["class"]:
                continue
            root = info["class"]
            while parents.get(root):
                root = parents[root]
            if f"delete_{snake(root)}" in delete_ops:
                own_junctions.setdefault(root, []).append(t)
        for root, tables in own_junctions.items():
            lld["design_findings"].append(
                f"FR-16 lists junction records as deletion blockers. Read literally, {root} cannot be deleted while "
                f"its own {', '.join(sorted(tables))} rows exist. The DDL keeps ON DELETE RESTRICT, so "
                f"delete_{snake(root)} must remove those rows first. FR-16 should state whether an entity's own "
                f"junction rows count as references.")
        spec = build_spec_outputs(req, model, hld, lld, erd)
        hld["component_contracts"] = spec["component_contracts"]
        lld["data_description"] = spec["data_description"]
        lld["detailed_use_cases"] = spec["detailed_use_cases"]
        lld["table_constraints"] = spec["table_constraints"]
        lld["user_interfaces"] = spec["user_interfaces"]
        log(self.name, f"LLD: {len(lld['services'])} services, {n_ops} operations, "
                       f"{len(lld['repositories'])} repositories, {len(lld['api'])} REST endpoints, "
                       f"{len(lld['design_findings'])} design findings, "
                       f"{len(lld['detailed_use_cases'])} detailed use cases, "
                       f"{len(lld['user_interfaces'])} UI screens")

        verification = sql.verify_ddl(ddl, len(erd["entities"]), enums, table_map)
        pkg = codegen.generate(lld, DESIGN / "code_skeleton")
        verification += codegen.verify(pkg, lld)
        passed = sum(v["passed"] for v in verification)
        log(self.name, f"verification: {passed}/{len(verification)} checks passed (SQLite DDL + generated code)")
        for v in verification:
            if not v["passed"]:
                log(self.name, f"FAILED {v['check']} ({v['requirement']}): {v['detail']}")

        pngs = diagrams.write_all(hld, lld, project, DESIGN / "diagrams", TOOLS_BIN / "plantuml.jar")
        log(self.name, f"rendered {len(pngs)} design diagrams")

        meta = {"project": project, "requirements_message": req["message_id"], "modelling_message": model["message_id"]}
        (DESIGN / "HLD.md").write_text(docs.hld_markdown(hld, meta), encoding="utf-8")
        (DESIGN / "LLD.md").write_text(docs.lld_markdown(lld, meta, verification), encoding="utf-8")
        (DESIGN / "openapi.json").write_text(json.dumps(docs.openapi(lld, project), indent=2), encoding="utf-8")
        spec = {"meta": meta, "hld": {k: v for k, v in hld.items() if not k.startswith("_")}, "lld": lld,
                "verification": verification}
        (DESIGN / "design_spec.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")

        artifacts = {
            "hld": _rel(DESIGN / "HLD.md"),
            "lld": _rel(DESIGN / "LLD.md"),
            "design_spec": _rel(DESIGN / "design_spec.json"),
            "schema_sql": _rel(DESIGN / "schema.sql"),
            "openapi": _rel(DESIGN / "openapi.json"),
            "code_skeleton": _rel(pkg),
            "diagrams": {k: _rel(v) for k, v in pngs.items()},
        }
        publish(TOPIC_DESIGN, self.name, {
            "project": project,
            "inputs": [req["message_id"], model["message_id"]],
            "summary": {
                "components": [c["name"] for c in hld["components"]],
                "services": [s["name"] for s in lld["services"]],
                "operations": n_ops,
                "rest_endpoints": len(lld["api"]),
                "design_findings": len(lld["design_findings"]),
                "verification_passed": f"{passed}/{len(verification)}",
            },
            "artifacts": artifacts,
            # Payload the Coding Agent is specified to consume (Assignment 5).
            "requirements": req["requirements"],
            "use_case_model": model["use_case_model"],
            "erd_model": erd,
            "enumerations": lld["enumerations"],
            "subtype_mapping": lld["subtype_mapping"],
            "data_description": lld["data_description"],
            "table_constraints": lld["table_constraints"],
            "detailed_use_cases": lld["detailed_use_cases"],
            "use_case_class_bindings": lld["use_case_class_bindings"],
            "traceability": hld["traceability"],
            "state_machine": lld["state_machine"],
            "sql_server": {
                "database": "ArtifactTraceability",
                "server": "localhost",
                "port": 1433,
                "driver": "ODBC Driver 17 for SQL Server",
                "trusted_connection": True,
                "username": None,
                "password": None,
            },
        })
        log(self.name, "design complete")
        return artifacts


def main() -> None:
    DesignAgent().run()


if __name__ == "__main__":
    main()
