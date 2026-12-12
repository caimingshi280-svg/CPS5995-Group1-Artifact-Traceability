# -*- coding: utf-8 -*-
"""Shared paths and logging for Assignment 3 agents."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # assignment3/
MESSAGES = ROOT / "messages"
LOGS = ROOT / "logs"
INPUTS = ROOT / "inputs"
OUTPUTS = ROOT / "outputs"
# Prefer course-root tools_bin/; fall back to a local copy if present.
TOOLS_BIN = next(
    (p for p in (ROOT.parent / "tools_bin", ROOT / "tools_bin") if (p / "plantuml.jar").exists()),
    ROOT.parent / "tools_bin",
)
EVALUATION = ROOT / "evaluation"
INTER_AGENT_LOG = LOGS / "inter_agent.log"

for d in (MESSAGES, LOGS, INPUTS, OUTPUTS, EVALUATION, TOOLS_BIN):
    d.mkdir(parents=True, exist_ok=True)


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def log(agent: str, message: str) -> None:
    line = f"[{utc_now()}] [{agent}] {message}"
    print(line)
    with INTER_AGENT_LOG.open("a", encoding="utf-8") as f:
        f.write(line + "\n")


def write_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))
