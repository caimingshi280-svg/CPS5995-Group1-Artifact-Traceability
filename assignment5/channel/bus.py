# -*- coding: utf-8 -*-
"""Shared paths, logging, and the topic-based inter-agent channel."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MESSAGES = ROOT / "messages"
LOGS = ROOT / "logs"
INPUTS = ROOT / "inputs"
OUTPUTS = ROOT / "outputs"
DESIGN = OUTPUTS / "design"
CODE = OUTPUTS / "code"
# Prefer course-root tools_bin/; fall back to a local copy if present.
TOOLS_BIN = next(
    (p for p in (ROOT.parent / "tools_bin", ROOT / "tools_bin") if (p / "plantuml.jar").exists()),
    ROOT.parent / "tools_bin",
)
EVALUATION = ROOT / "evaluation"
INTER_AGENT_LOG = LOGS / "inter_agent.log"

TOPIC_REQUIREMENTS = "requirements"
TOPIC_MODELLING = "modelling"
TOPIC_DESIGN = "design"
TOPIC_DDL = "ddl"
TOPIC_SQL_RESULT = "sql_result"
TOPIC_CODING = "coding"

for d in (MESSAGES, LOGS, INPUTS, OUTPUTS, DESIGN, CODE, EVALUATION, TOOLS_BIN):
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


def publish(topic: str, sender: str, payload: dict) -> Path:
    """Write a message for a topic and move the topic pointer to it."""
    message_id = f"{topic}-{utc_now().replace(':', '').replace('-', '')}"
    envelope = {
        "message_id": message_id,
        "topic": topic,
        "from": sender,
        "timestamp": utc_now(),
        **payload,
    }
    path = MESSAGES / f"{message_id}.json"
    write_json(path, envelope)
    write_json(MESSAGES / f"latest_{topic}.json", {"path": path.name, "message_id": message_id})
    log(sender, f"published topic={topic} message_id={message_id} path={path.name}")
    return path


def consume(topic: str, consumer: str, expected_sender: str) -> dict:
    """Read the latest message on a topic; reject messages from any other sender."""
    pointer = MESSAGES / f"latest_{topic}.json"
    if not pointer.exists():
        raise FileNotFoundError(f"No message on topic '{topic}'. Run the upstream agent first.")
    path = MESSAGES / read_json(pointer)["path"]
    message = read_json(path)
    if message.get("from") != expected_sender:
        raise RuntimeError(
            f"Topic '{topic}' message came from {message.get('from')!r}, expected {expected_sender!r}"
        )
    log(consumer, f"consumed topic={topic} message_id={message['message_id']} from={message['from']}")
    return message
