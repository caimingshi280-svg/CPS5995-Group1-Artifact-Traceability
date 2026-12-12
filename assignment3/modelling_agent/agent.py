# -*- coding: utf-8 -*-
"""AI Modelling Agent — receive channel payload only; call external modelling tools."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from channel.bus import MESSAGES, OUTPUTS, TOOLS_BIN, log, read_json
from modelling_agent.tools.erd_adapter import build_dbml, render_erd_png
from modelling_agent.tools.papyrus_adapter import create_papyrus_project

PAPYRUS_PROJECT = OUTPUTS / "PapyrusProject_ArtifactTraceability"


class ModellingAgent:
    name = "modelling_agent"

    def __init__(self, message_path: Path | None = None, allow_manual_path: bool = False):
        self.allow_manual_path = allow_manual_path
        self.message_path = message_path

    def _resolve_message(self) -> Path:
        if self.message_path is not None:
            if not self.allow_manual_path:
                raise RuntimeError(
                    "Refusing manually supplied message path. "
                    "Data must arrive via the automated channel (messages/latest.json)."
                )
            return self.message_path

        latest = MESSAGES / "latest.json"
        if not latest.exists():
            raise FileNotFoundError(
                "No channel message found. Run Requirements Agent first."
            )
        meta = read_json(latest)
        path = MESSAGES / meta["path"]
        if not path.exists():
            raise FileNotFoundError(f"Channel payload missing: {path}")
        return path

    def run(self) -> dict:
        path = self._resolve_message()
        payload = read_json(path)
        log(
            self.name,
            f"received message_id={payload.get('message_id')} from={payload.get('from')} path={path}",
        )
        if payload.get("from") != "requirements_agent":
            raise RuntimeError("Payload must originate from requirements_agent")

        jar = TOOLS_BIN / "plantuml.jar"
        results = {}

        log(self.name, f"papyrus_connect creating project at {PAPYRUS_PROJECT}")
        papyrus = create_papyrus_project(payload, PAPYRUS_PROJECT, jar, OUTPUTS)
        results.update(papyrus)
        log(self.name, f"papyrus_usecase -> {papyrus['usecase']} status=ok")
        log(self.name, f"papyrus_class -> {papyrus['class']} status=ok")
        log(self.name, f"papyrus_project -> {papyrus['project']} status=ok")

        dbml_path = OUTPUTS / "schema.dbml"
        dbml_path.write_text(build_dbml(payload), encoding="utf-8")
        erd_path = OUTPUTS / "erd.png"
        render_erd_png(payload, erd_path)
        results["erd"] = str(erd_path)
        results["dbml"] = str(dbml_path)
        log(self.name, f"erd_tool -> {erd_path} (dbml={dbml_path}) status=ok")

        covered = {
            fr
            for uc in payload.get("use_cases_hints", [])
            for fr in uc.get("related_fr", [])
        }
        functional = [
            r["id"] for r in payload.get("requirements", [])
            if str(r.get("id", "")).startswith("FR")
        ]
        missing = [f for f in functional if f not in covered]
        if missing:
            log(self.name, f"model check: FRs without a use case = {', '.join(missing)}")
        else:
            log(self.name, "model check: every functional requirement has a use-case hint")

        log(self.name, "modelling complete; returning diagram outputs")
        return results


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--message", type=Path, default=None)
    parser.add_argument("--allow-manual-feed", action="store_true")
    args = parser.parse_args()
    ModellingAgent(args.message, allow_manual_path=args.allow_manual_feed).run()


if __name__ == "__main__":
    main()
