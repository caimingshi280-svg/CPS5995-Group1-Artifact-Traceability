# -*- coding: utf-8 -*-
"""Map each functional requirement to one Python function and at least one use case."""
from __future__ import annotations


# One dedicated function per functional requirement (Assignment 5).
# Use-case names must match the Modelling Agent output.
FUNCTIONS = [
    {"id": "FR-01", "function": "fr01_create_artifact",
     "use_cases": ["Register Artifact"],
     "tables": ["artifact"],
     "summary": "Insert an Artifact row with unique artifactId, required name, required locationURI, optional description, and one ArtifactType."},
    {"id": "FR-02", "function": "fr02_update_artifact_metadata",
     "use_cases": ["Update Artifact Metadata"],
     "tables": ["artifact"],
     "summary": "Update name, locationURI, description; refuse changes to artifactId and ArtifactType."},
    {"id": "FR-03", "function": "fr03_manage_stakeholder",
     "use_cases": ["Manage Stakeholder"],
     "tables": ["stakeholder"],
     "summary": "Create or update a Stakeholder; contactId unique when provided."},
    {"id": "FR-04", "function": "fr04_create_artifact_version",
     "use_cases": ["Create Artifact Version"],
     "tables": ["artifact_version", "structured_timestamp"],
     "summary": "Insert a Version with unique versionId, optional changeComment, required createdBy and timestamp."},
    {"id": "FR-05", "function": "fr05_create_traceability_link",
     "use_cases": ["Create Traceability Link"],
     "tables": ["traceability_link"],
     "summary": "Insert a TraceabilityLink after FR-07 validation; initial status PROPOSED."},
    {"id": "FR-06", "function": "fr06_attach_trace_evidence",
     "use_cases": ["Attach Trace Evidence"],
     "tables": ["trace_evidence", "structured_timestamp"],
     "summary": "Insert TraceEvidence for a link with unique evidenceId, createdBy, and recordedAt."},
    {"id": "FR-07", "function": "fr07_validate_traceability_link",
     "use_cases": ["Validate Traceability Link"],
     "tables": ["traceability_rule", "rule_allowed_link_kind_junction", "trace_rule_artifacttype_junction", "artifact"],
     "summary": "Closed-world isLinkValid check against TraceabilityRule rows."},
    {"id": "FR-08", "function": "fr08_set_requirement_priority",
     "use_cases": ["Set Requirement Priority"],
     "tables": ["artifact_requirement"],
     "summary": "Store priority in {High, Medium, Low} on a RequirementArtifact."},
    {"id": "FR-09", "function": "fr09_associate_requirement_stakeholders",
     "use_cases": ["Associate Requirement Stakeholders"],
     "tables": ["req_stakeholder_junction"],
     "summary": "Add or remove many-to-many rows between RequirementArtifact and Stakeholder."},
    {"id": "FR-10", "function": "fr10_classify_artifact",
     "use_cases": ["Register Artifact"],
     "tables": ["artifact", "artifact_requirement", "artifact_model", "artifact_code",
                "artifact_test", "artifact_hardware", "artifact_document"],
     "summary": "Classify an Artifact by exactly one ArtifactType and insert the subtype row when one exists."},
    {"id": "FR-11", "function": "fr11_update_trace_status",
     "use_cases": ["Update Trace Status"],
     "tables": ["traceability_link", "trace_status_change", "structured_timestamp"],
     "summary": "Change TraceStatus along permitted transitions; keep previous status, actor, and note."},
    {"id": "FR-12", "function": "fr12_describe_persisted_schema",
     "use_cases": [],
     "tables": [],
     "summary": "Report the live relational schema (tables, keys) that persist the designed entities."},
    {"id": "FR-13", "function": "fr13_query_artifact_impact",
     "use_cases": ["Query Artifact Impact"],
     "tables": ["artifact", "traceability_link"],
     "summary": "Query artifacts by type and keyword; return incoming and outgoing links."},
    {"id": "FR-14", "function": "fr14_record_structured_timestamp",
     "use_cases": ["Create Artifact Version"],
     "tables": ["structured_timestamp"],
     "summary": "Insert a StructuredTimestamp; reject values outside FR-14 ranges."},
    {"id": "FR-15", "function": "fr15_configure_traceability_rule",
     "use_cases": ["Configure Traceability Rule", "Validate Traceability Link"],
     "tables": ["traceability_rule", "rule_allowed_link_kind_junction", "trace_rule_artifacttype_junction"],
     "summary": "Create a TraceabilityRule with permitted kinds and applicable artifact types."},
    {"id": "FR-16", "function": "fr16_delete_if_unreferenced",
     "use_cases": [],
     "tables": ["artifact", "stakeholder", "traceability_link", "traceability_rule"],
     "summary": "Delete Artifact/Stakeholder/TraceabilityLink/TraceabilityRule only when nothing still references it."},
]


def build_traceability(design: dict) -> list[dict]:
    uc_ids = {uc["name"]: f"UC-{i:02d}" for i, uc in enumerate(design["use_case_model"]["use_cases"], 1)}
    by_fr = {t["requirement"]: t for t in design.get("traceability", [])}
    rows = []
    for spec in FUNCTIONS:
        modelled = by_fr.get(spec["id"], {})
        use_cases = spec["use_cases"] or modelled.get("use_cases") or []
        owner = next(
            (uc.get("owning_class") for uc in design.get("detailed_use_cases") or []
             if uc.get("name") in (spec["use_cases"] or []) and uc.get("owning_class")),
            None,
        )
        if spec["id"] == "FR-12":
            owner = "PersistedSchema"
        elif spec["id"] == "FR-14":
            owner = owner or "StructuredTimestamp"
        elif spec["id"] == "FR-16":
            owner = owner or "Artifact"
        rows.append({
            "requirement_id": spec["id"],
            "requirement_text": next((r["text"] for r in design["requirements"] if r["id"] == spec["id"]), ""),
            "python_function": spec["function"],
            "owning_class": owner or "—",
            "use_cases": use_cases,
            "use_case_ids": [uc_ids[n] for n in use_cases if n in uc_ids],
            "tables": spec["tables"],
            "summary": spec["summary"],
        })
    return rows


def alignment_errors(design: dict, rows: list[dict]) -> list[str]:
    errors = []
    frs = [r["id"] for r in design["requirements"] if r["id"].startswith("FR-")]
    covered = {r["requirement_id"] for r in rows}
    for fr in frs:
        if fr not in covered:
            errors.append(f"Missing requirement: no Python function for {fr}.")
    for uc in design["use_case_model"]["use_cases"]:
        if not any(uc["name"] in r["use_cases"] for r in rows):
            errors.append(f"Use case {uc['name']!r} has no corresponding Python function.")
    known_tables = {t["table"] for t in design.get("table_constraints", [])}
    for r in rows:
        for t in r["tables"]:
            if t not in known_tables:
                errors.append(f"Mismatched entity: {r['python_function']} names table {t!r} which is not in the ER model.")
    return errors
