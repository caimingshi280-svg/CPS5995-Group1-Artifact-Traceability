# -*- coding: utf-8 -*-
"""AI Modelling Agent — consume the requirements topic, build models, publish the modelling topic."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from channel.bus import (
    OUTPUTS,
    ROOT as PROJECT_ROOT,
    TOOLS_BIN,
    TOPIC_MODELLING,
    TOPIC_REQUIREMENTS,
    consume,
    log,
    publish,
)
from modelling_agent.tools.erd_adapter import build_dbml, render_erd_png
from modelling_agent.tools.papyrus_adapter import create_papyrus_project

PAPYRUS_PROJECT = OUTPUTS / "PapyrusProject_ArtifactTraceability"


def _rel(path: str | Path) -> str:
    return Path(path).resolve().relative_to(PROJECT_ROOT).as_posix()


def _relationships(tables: list[dict]) -> list[dict]:
    """ERD relationships derived from foreign keys (many child rows to one parent row)."""
    rels = []
    for table in tables:
        for fk in table.get("foreign_keys", []):
            pk_cols = [c["name"] for c in table["columns"] if c.get("pk")]
            one_to_one = pk_cols == [fk["column"]]
            rels.append(
                {
                    "parent": fk["ref_table"],
                    "child": table["name"],
                    "fk_column": fk["column"],
                    "parent_column": fk["ref_column"],
                    "cardinality": "1:0..1" if one_to_one else "1:N",
                }
            )
    return rels


def _coverage(requirements: list[dict], use_cases: list[dict]) -> dict:
    covered = {fr for uc in use_cases for fr in uc.get("related_fr", [])}
    functional = [r["id"] for r in requirements if r["id"].startswith("FR")]
    quality = [r["id"] for r in requirements if r["id"].startswith("NFR")]
    return {
        "functional_covered_by_use_cases": sorted(f for f in functional if f in covered),
        "functional_not_in_use_cases": sorted(f for f in functional if f not in covered),
        "quality_requirements": quality,
    }


class ModellingAgent:
    name = "modelling_agent"

    def run(self) -> dict:
        req_msg = consume(TOPIC_REQUIREMENTS, self.name, expected_sender="requirements_agent")
        jar = TOOLS_BIN / "plantuml.jar"

        log(self.name, f"papyrus_connect creating project at {PAPYRUS_PROJECT.name}")
        papyrus = create_papyrus_project(req_msg, PAPYRUS_PROJECT, jar, OUTPUTS)
        log(self.name, f"use case diagram -> {_rel(papyrus['usecase'])} status=ok")
        log(self.name, f"class diagram -> {_rel(papyrus['class'])} status=ok")

        dbml_path = OUTPUTS / "schema.dbml"
        dbml_path.write_text(build_dbml(req_msg), encoding="utf-8")
        erd_path = OUTPUTS / "erd.png"
        render_erd_png(req_msg, erd_path)
        log(self.name, f"erd_tool -> {_rel(erd_path)} status=ok")

        coverage = _coverage(req_msg["requirements"], req_msg["use_cases_hints"])
        log(
            self.name,
            "model check: FRs without a use case = "
            + (", ".join(coverage["functional_not_in_use_cases"]) or "none"),
        )

        generalizations = [
            {"parent": parent, "child": cls["name"]}
            for cls in req_msg["classes"]
            for parent in cls.get("superclasses", [])
        ]
        associations = [
            {"source": cls["name"], **assoc}
            for cls in req_msg["classes"]
            for assoc in cls.get("associations", [])
        ]

        modelling_payload = {
            "to": ["design_agent"],
            "project": req_msg["project"],
            "source_message_id": req_msg["message_id"],
            "use_case_model": {
                "actors": sorted({a for uc in req_msg["use_cases_hints"] for a in uc["actors"]}),
                "use_cases": req_msg["use_cases_hints"],
            },
            "class_model": {
                "classes": req_msg["classes"],
                "enumerations": req_msg["enumerations"],
                "generalizations": generalizations,
                "associations": associations,
            },
            "erd_model": {
                "entities": req_msg["tables"],
                "relationships": _relationships(req_msg["tables"]),
            },
            "coverage": coverage,
            "artifacts": {
                "papyrus_project": _rel(papyrus["project"]),
                "papyrus_uml_model": _rel(papyrus["uml"]),
                "use_case_diagram": _rel(papyrus["usecase"]),
                "class_diagram": _rel(papyrus["class"]),
                "erd_diagram": _rel(erd_path),
                "dbml": _rel(dbml_path),
            },
        }
        publish(TOPIC_MODELLING, self.name, modelling_payload)
        log(self.name, "modelling complete")
        return modelling_payload["artifacts"]


def main() -> None:
    ModellingAgent().run()


if __name__ == "__main__":
    main()
