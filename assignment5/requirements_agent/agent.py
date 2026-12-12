# -*- coding: utf-8 -*-
"""AI Requirements Agent — analyse SRS, extract classes/tables, publish payload."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from channel.bus import INPUTS, TOPIC_REQUIREMENTS, log, publish
from requirements_agent.extractors import (
    derive_use_case_hints,
    extract_classes_from_requirements,
    extract_requirements,
    extract_tables,
    load_srs_text,
)


class RequirementsAgent:
    name = "requirements_agent"

    def __init__(self, srs_path: Path | None = None):
        self.srs_path = srs_path or (INPUTS / "srs_raw.txt")

    def run(self) -> Path:
        log(self.name, f"loading SRS from {self.srs_path}")
        if not self.srs_path.exists():
            raise FileNotFoundError(f"SRS input missing: {self.srs_path}")

        srs_text = load_srs_text(self.srs_path)
        requirements = extract_requirements(srs_text)
        log(self.name, f"analysed requirements count={len(requirements)}")

        classes, enumerations = extract_classes_from_requirements(requirements)
        tables = extract_tables()
        use_cases = derive_use_case_hints(requirements)
        log(
            self.name,
            f"extracted classes={len(classes)} enums={len(enumerations)} "
            f"tables={len(tables)} use_case_hints={len(use_cases)}",
        )

        payload = {
            "to": ["modelling_agent", "design_agent"],
            "project": "Artifact Traceability System",
            "requirements": requirements,
            "classes": classes,
            "enumerations": enumerations,
            "tables": tables,
            "use_cases_hints": use_cases,
            "source_document": str(self.srs_path.name),
        }
        return publish(TOPIC_REQUIREMENTS, self.name, payload)


def main() -> None:
    RequirementsAgent().run()


if __name__ == "__main__":
    main()
