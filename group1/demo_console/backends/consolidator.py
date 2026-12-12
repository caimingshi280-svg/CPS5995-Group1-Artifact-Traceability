"""Group-1 supervision helpers for the consolidation stage."""
from __future__ import annotations

from .agent_runner import load_baseline, load_demo_script, load_students


def student_rows() -> list[dict]:
    return load_students()["students"]


def review_samples() -> list[dict]:
    return load_students()["review_samples"]


def suggested_decisions() -> dict[str, str]:
    seq = load_demo_script().get("decision_sequence", [])
    return {item["sample_id"]: item["decision"] for item in seq}


def build_baseline_payload() -> dict:
    base = load_baseline()
    return {
        "brq_count": len(base["functional"]),
        "bnfr_count": len(base["nonfunctional"]),
        "functional": base["functional"],
        "nonfunctional": base["nonfunctional"],
        "handoff": "Ready for Modeling Agent (filtered UC / Class / ER + BRQ IDs)",
    }
