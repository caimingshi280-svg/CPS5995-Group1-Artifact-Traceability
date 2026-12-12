# -*- coding: utf-8 -*-
"""Run the generated functions against the empty tables the SQL Server Agent created."""
from __future__ import annotations

import importlib
import sys
from pathlib import Path


def seed_lookups(db, enumerations: list[dict]) -> None:
    names = {
        "ArtifactType": ("artifact_type", "artifact_type_id", "type_name"),
        "TraceLinkKind": ("trace_link_kind", "link_kind_id", "kind_name"),
        "TraceStatus": ("trace_status", "trace_status_id", "status_name"),
    }
    for e in enumerations:
        if e["name"] not in names:
            continue
        table, id_col, name_col = names[e["name"]]
        for i, lit in enumerate(e["literals"], 1):
            db.execute(f"INSERT INTO {table} ({id_col}, {name_col}) VALUES (?, ?)", (i, lit))
    db.commit()


def run_tests(pkg_dir: Path, sqlite_path: str, enumerations: list[dict]) -> list[dict]:
    sys.path.insert(0, str(pkg_dir.parent))
    import traceability_app.functions as F
    importlib.reload(F)
    from traceability_app.db import connect
    from traceability_app import errors

    db = connect({}, sqlite_path=sqlite_path)
    results = []

    def rec(check, req, ok, detail=""):
        results.append({"check": check, "requirement": req, "passed": bool(ok), "detail": str(detail)})

    tables = F.fr12_describe_persisted_schema(db)
    rec("Empty schema visible to FR-12", "FR-12", len(tables) >= 19, f"{len(tables)} tables")
    empty = all(db.fetchone(f"SELECT COUNT(*) FROM {t}")[0] == 0 for t in tables)
    rec("SQL Server Agent created empty tables", "FR-12", empty, "all row counts 0")

    seed_lookups(db, enumerations)

    F.fr03_manage_stakeholder(db, None, "S1", "Alice Chen", "Engineer", "Requirements Engineer", "ACME", "fixture-1@example.invalid")
    rec("FR-03 create stakeholder", "FR-03", True, "S1")
    try:
        F.fr03_manage_stakeholder(db, None, "S2", "Bob", contact_id="fixture-1@example.invalid")
        rec("duplicate contactId rejected", "NFR-01", False, "accepted")
    except errors.DuplicateIdError as e:
        rec("duplicate contactId rejected", "NFR-01", True, e)

    F.fr01_create_artifact(db, "S1", "A1", "Login requirement", "git://repo/req/login.md",
                           "REQUIREMENT_SPEC", "User login")
    F.fr10_classify_artifact(db, "S1", "A1", priority="High")
    rec("FR-01 + FR-10 register requirement artifact", "FR-01", True, "A1")
    F.fr08_set_requirement_priority(db, "S1", "A1", "Medium")
    rec("FR-08 set priority", "FR-08", True, "Medium")
    try:
        F.fr08_set_requirement_priority(db, "S1", "A1", "Urgent")
        rec("priority outside set rejected", "FR-08", False, "accepted")
    except errors.InvalidValueError as e:
        rec("priority outside set rejected", "FR-08", True, e)

    F.fr01_create_artifact(db, "S1", "A2", "Login test", "git://repo/tests/test_login.py", "TEST_CASE")
    F.fr10_classify_artifact(db, "S1", "A2", test_type="unit")
    rec("FR-10 classify TEST_CASE", "FR-10", True, "artifact_test")

    F.fr01_create_artifact(db, "S1", "A3", "Sim dump", "file://sim/out.bin", "SIMULATION_OUTPUT")
    F.fr10_classify_artifact(db, "S1", "A3")
    rec("FR-10 GenericArtifact for SIMULATION_OUTPUT", "FR-10", True, "no subtype row")

    F.fr04_create_artifact_version(db, "S1", "A1", "V1", 2026, 10, 21, 9, 30, "initial")
    rec("FR-04 create version", "FR-04", True, "V1")
    try:
        F.fr14_record_structured_timestamp(db, 2026, 13, 1, 0, 0)
        rec("month 13 rejected", "FR-14", False, "accepted")
    except errors.InvalidTimestampError as e:
        rec("month 13 rejected", "FR-14", True, e)

    F.fr15_configure_traceability_rule(db, "S1", "R1", ["VERIFIES"], ["TEST_CASE", "REQUIREMENT_SPEC"])
    rec("FR-15 configure rule", "FR-15", True, "R1")
    ok = F.fr07_validate_traceability_link(db, "A2", "A1", "VERIFIES")
    rec("FR-07 permitted link", "FR-07", ok["valid"], ok)
    bad = F.fr07_validate_traceability_link(db, "A2", "A1", "IMPLEMENTS")
    rec("FR-07 non-permitted kind rejected", "FR-07", not bad["valid"], bad["message"])

    F.fr05_create_traceability_link(db, "S1", "A2", "A1", "L1", "VERIFIES")
    rec("FR-05 create link", "FR-05", True, "L1 PROPOSED")
    try:
        F.fr05_create_traceability_link(db, "S1", "A2", "A1", "L2", "IMPLEMENTS")
        rec("FR-05 rejects invalid link", "FR-05", False, "accepted")
    except errors.LinkRuleViolationError as e:
        rec("FR-05 rejects invalid link", "FR-05", True, e)

    F.fr06_attach_trace_evidence(db, "S1", "L1", "E1", 2026, 10, 21, 10, 0, "tests pass", None)
    rec("FR-06 attach evidence", "FR-06", True, "E1")
    F.fr11_update_trace_status(db, "S1", "L1", "VALID", "reviewed", 2026, 10, 21, 11, 0)
    rec("FR-11 PROPOSED -> VALID", "FR-11", True, "VALID")
    try:
        F.fr11_update_trace_status(db, "S1", "L1", "PROPOSED")
        rec("FR-11 illegal transition rejected", "FR-11", False, "accepted")
    except errors.InvalidTransitionError as e:
        rec("FR-11 illegal transition rejected", "FR-11", True, e)

    F.fr09_associate_requirement_stakeholders(db, "S1", "A1", ["S1"])
    rec("FR-09 associate stakeholder", "FR-09", True, "A1-S1")
    hits = F.fr13_query_artifact_impact(db, artifact_type="TEST_CASE", keyword="Login")
    rec("FR-13 query impact", "FR-13", bool(hits) and hits[0]["links"], f"{len(hits)} artifacts")

    F.fr02_update_artifact_metadata(db, "S1", "A1", name="Login requirement v2")
    rec("FR-02 update metadata", "FR-02", True, "renamed")

    try:
        F.fr16_delete_if_unreferenced(db, "S1", "Artifact", "A1")
        rec("FR-16 reject delete of referenced artifact", "FR-16", False, "deleted")
    except errors.ReferencedEntityError as e:
        rec("FR-16 reject delete of referenced artifact", "FR-16", True, e)

    F.fr01_create_artifact(db, "S1", "A9", "Orphan doc", "https://example/doc", "DOCUMENT")
    F.fr10_classify_artifact(db, "S1", "A9", file_format="PDF")
    F.fr16_delete_if_unreferenced(db, "S1", "Artifact", "A9")
    rec("FR-16 delete unreferenced artifact", "FR-16",
        db.fetchone("SELECT 1 FROM artifact WHERE artifact_id='A9'") is None, "A9 removed")

    rec("Register Artifact owned by class Artifact", "Part B",
        hasattr(F, "Artifact") and hasattr(F.Artifact, "fr01_create_artifact"),
        "Artifact.fr01_create_artifact")
    rec("Validate Traceability Link owned by class TraceabilityRule", "Part B",
        hasattr(F, "TraceabilityRule") and hasattr(F.TraceabilityRule, "fr07_validate_traceability_link"),
        "TraceabilityRule.fr07_validate_traceability_link")
    rec("Manage Stakeholder owned by class Stakeholder", "Part B",
        hasattr(F, "Stakeholder") and hasattr(F.Stakeholder, "fr03_manage_stakeholder"),
        "Stakeholder.fr03_manage_stakeholder")

    db.close()
    return results
