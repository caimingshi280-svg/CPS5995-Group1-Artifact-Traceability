"""Demo-mode Requirement Agent runner (streamable, no external API)."""
from __future__ import annotations

import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Generator

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"


def _load_json(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def load_text(name: str) -> str:
    return (DATA / name).read_text(encoding="utf-8")


def load_demo_script() -> dict:
    return _load_json("demo_script.json")


def load_students() -> dict:
    return _load_json("student_packages_summary.json")


def load_baseline() -> dict:
    return _load_json("brq_baseline.json")


def stream_agent_run(
    speed: float = 1.0,
) -> Generator[dict, None, None]:
    """Yield UI events: log / requirement / done."""
    script = load_demo_script()
    for step in script["agent_steps"]:
        time.sleep(max(0.05, step.get("delay_ms", 300) / 1000.0 / speed))
        yield {"type": "log", "message": step["log"]}

    for req in script["generated_requirements"]:
        time.sleep(max(0.08, 0.28 / speed))
        yield {"type": "requirement", "item": req}

    yield {
        "type": "done",
        "summary": {
            "fr": sum(1 for r in script["generated_requirements"] if r["id"].startswith("FR")),
            "nfr": sum(1 for r in script["generated_requirements"] if r["id"].startswith("NFR")),
            "total": len(script["generated_requirements"]),
        },
    }


def build_channel_message(requirements: list[dict]) -> dict:
    now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    message_id = f"msg-{now.replace(':', '').replace('-', '')}"
    return {
        "message_id": message_id,
        "from": "requirements_agent",
        "to": "modelling_agent",
        "timestamp": now,
        "project": "Traceability Framework",
        "requirements": requirements,
        "source_document": "project_description_short.txt",
        "note": "Demo Console publish — payload schema matches Assignment-3 channel handoff.",
    }
