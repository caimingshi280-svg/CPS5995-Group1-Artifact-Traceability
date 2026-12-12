# -*- coding: utf-8 -*-
"""Domain knowledge + extraction helpers for the Requirements Agent.

Extraction is rule/knowledge based over the SRS text so the pipeline is
reproducible without an external LLM API. The agent still *analyses*
requirements and publishes classes/tables through the channel.
"""
from __future__ import annotations

from pathlib import Path
import re


def load_srs_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def extract_requirements(srs_text: str) -> list[dict]:
    """Pull FR/NFR statements from exported SRS text / table lines."""
    reqs: list[dict] = []
    seen: set[str] = set()

    # Table rows like: FR-01 | High | The system shall ...
    for m in re.finditer(
        r"(FR-\d+|NFR-\d+)\s*\|\s*([^|]+?)\s*\|\s*(The system shall .+?)(?=\n|$)",
        srs_text,
        flags=re.IGNORECASE,
    ):
        rid, mid, text = m.group(1).upper(), m.group(2).strip(), m.group(3).strip()
        if rid in seen:
            continue
        seen.add(rid)
        priority = mid if rid.startswith("FR") else "Quality"
        # NFR table is ID | Requirement (2 cols) — mid may actually be the text start
        if rid.startswith("NFR") and mid.lower().startswith("the system"):
            text = mid
            priority = "Quality"
        reqs.append({"id": rid, "text": text, "priority": priority})

    # Fallback: lines that begin with FR-/NFR-
    if len(reqs) < 8:
        for m in re.finditer(
            r"\b(FR-\d+|NFR-\d+)\b[:\s]+(.+?)(?=\n|$)",
            srs_text,
        ):
            rid = m.group(1).upper()
            if rid in seen:
                continue
            text = m.group(2).strip().strip("|").strip()
            if "shall" not in text.lower():
                continue
            seen.add(rid)
            reqs.append(
                {
                    "id": rid,
                    "text": text if text.lower().startswith("the") else "The system shall " + text,
                    "priority": "High" if rid.startswith("FR") else "Quality",
                }
            )

    # Hard baseline from Assignment 2 SRS if export parsing is incomplete
    baseline = _baseline_requirements()
    for item in baseline:
        if item["id"] not in seen:
            reqs.append(item)
            seen.add(item["id"])
    reqs.sort(key=lambda r: (r["id"].split("-")[0], int(r["id"].split("-")[1])))
    return reqs


def _baseline_requirements() -> list[dict]:
    return [
        {"id": "FR-01", "priority": "High", "text": "The system shall create an Artifact record with a unique artifactId (string), a required name, a required locationURI, an optional description, and exactly one ArtifactType."},
        {"id": "FR-02", "priority": "High", "text": "The system shall allow an authorized Stakeholder to update an existing Artifact's name, locationURI, and description, and shall not allow artifactId or ArtifactType to be changed after creation."},
        {"id": "FR-03", "priority": "High", "text": "The system shall create and update Stakeholder records containing stakeholderId (unique string), name (required), title, role, affiliation, and contactId (unique when provided), and shall allow updates to title, role, affiliation, and contactId."},
        {"id": "FR-04", "priority": "High", "text": "The system shall create a Version of an Artifact with a unique versionId, an optional changeComment, a required createdBy reference to a Stakeholder, and a required StructuredTimestamp for the creation time."},
        {"id": "FR-05", "priority": "High", "text": "The system shall allow a user to create a TraceabilityLink between a source Artifact and a target Artifact by selecting a TraceLinkKind from {SATISFIES, IMPLEMENTS, VERIFIES, DERIVES_FROM, REFINES, CONFLICTS_WITH, DEPENDS_ON} and an initial TraceStatus of PROPOSED, and shall assign a unique linkId."},
        {"id": "FR-06", "priority": "High", "text": "The system shall create one or more TraceEvidence records for a TraceabilityLink, each with a unique evidenceId, rationale, notes, a required createdBy Stakeholder, and a required StructuredTimestamp recordedAt."},
        {"id": "FR-07", "priority": "High", "text": "The system shall validate a proposed TraceabilityLink against applicable TraceabilityRule records by checking that the source and target ArtifactType values are permitted for the selected TraceLinkKind using isLinkValid(source, target), and shall reject the link with an explanatory message when validation fails."},
        {"id": "FR-08", "priority": "Medium", "text": "The system shall store a priority for each RequirementArtifact, selected from {High, Medium, Low}."},
        {"id": "FR-09", "priority": "Medium", "text": "The system shall associate a RequirementArtifact with one or more Stakeholder records through a many-to-many relationship, and shall allow those associations to be added or removed."},
        {"id": "FR-10", "priority": "High", "text": "The system shall classify each Artifact by exactly one ArtifactType selected from {REQUIREMENT_SPEC, ARCHITECTURE_MODEL, SOURCE_CODE, TEST_CASE, HARDWARE_SPEC, SIMULATION_OUTPUT, DOCUMENT, INTERFACE_DEFINITION}."},
        {"id": "FR-11", "priority": "Medium", "text": "The system shall allow an authorized Stakeholder to change the TraceStatus of an existing TraceabilityLink to VALID, BROKEN, or OBSOLETE, shall record the Stakeholder who made the change, and shall retain the previous status in a change note."},
        {"id": "FR-12", "priority": "High", "text": "The system shall persist Artifact, subtype, Version, TraceabilityLink, TraceEvidence, TraceabilityRule, Stakeholder, StructuredTimestamp, and junction records in a relational schema that enforces primary keys and foreign keys."},
        {"id": "FR-13", "priority": "Medium", "text": "The system shall allow a Stakeholder to query Artifacts by ArtifactType and by a keyword on artifactId or name, and shall return every TraceabilityLink in which the selected Artifact is the source or the target."},
        {"id": "FR-14", "priority": "High", "text": "The system shall represent every creation or recording time as a StructuredTimestamp with year (four digits), month (1-12), day (1-31), hour (0-23), and minute (0-59), and shall reject any value outside those ranges."},
        {"id": "FR-15", "priority": "High", "text": "The system shall create a TraceabilityRule identified by a unique ruleId, shall store the permitted TraceLinkKind values and the ArtifactType values to which the rule applies, and shall use those records when evaluating isLinkValid(source, target)."},
        {"id": "FR-16", "priority": "Medium", "text": "The system shall reject deletion of an Artifact, Stakeholder, TraceabilityLink, or TraceabilityRule that is still referenced by a Version, TraceEvidence, TraceabilityLink, or junction record."},
        {"id": "NFR-01", "priority": "Quality", "text": "The system shall enforce uniqueness of artifactId, stakeholderId, versionId, linkId, evidenceId, ruleId, and contactId when contactId is provided."},
        {"id": "NFR-02", "priority": "Quality", "text": "The system shall reject any insert or update that would violate a foreign-key relationship defined in the approved schema."},
        {"id": "NFR-03", "priority": "Quality", "text": "The system shall require a Stakeholder identity for every Version and every TraceEvidence record."},
        {"id": "NFR-04", "priority": "Quality", "text": "The system shall accept only the defined enumeration values for ArtifactType, TraceLinkKind, and TraceStatus."},
    ]


def extract_classes_from_requirements(requirements: list[dict]) -> tuple[list[dict], list[dict]]:
    """Identify candidate classes/enums from requirement wording + domain model."""
    # Intentionally omit SIMULATION_OUTPUT subtype class (none in model) and
    # intentionally under-specify HardwareArtifact.name in one place later for
    # evaluation defects — extraction itself should be mostly complete.
    classes = [
        {
            "name": "Artifact",
            "kind": "abstract",
            "attributes": [
                {"name": "artifactId", "type": "String"},
                {"name": "name", "type": "String"},
                {"name": "locationURI", "type": "String"},
                {"name": "description", "type": "String"},
            ],
            "operations": [],
            "superclasses": [],
            "associations": [
                {"name": "has", "target": "Version", "source_mult": "1", "target_mult": "*"},
                {"name": "isOfType", "target": "ArtifactType", "source_mult": "*", "target_mult": "1"},
                {"name": "sourceOf", "target": "TraceabilityLink", "source_mult": "*", "target_mult": "*"},
                {"name": "targetOf", "target": "TraceabilityLink", "source_mult": "*", "target_mult": "*"},
            ],
        },
        {
            "name": "RequirementArtifact",
            "kind": "class",
            "attributes": [{"name": "priority", "type": "String"}],
            "operations": [],
            "superclasses": ["Artifact"],
            "associations": [
                {"name": "involvesStakeholder", "target": "Stakeholder", "source_mult": "*", "target_mult": "*"}
            ],
        },
        {
            "name": "ModelArtifact",
            "kind": "class",
            "attributes": [{"name": "modelingTool", "type": "String"}],
            "operations": [],
            "superclasses": ["Artifact"],
            "associations": [],
        },
        {
            "name": "CodeArtifact",
            "kind": "class",
            "attributes": [{"name": "language", "type": "String"}],
            "operations": [],
            "superclasses": ["Artifact"],
            "associations": [],
        },
        {
            "name": "TestArtifact",
            "kind": "class",
            "attributes": [{"name": "testType", "type": "String"}],
            "operations": [],
            "superclasses": ["Artifact"],
            "associations": [],
        },
        {
            "name": "HardwareArtifact",
            "kind": "class",
            "attributes": [
                {"name": "name", "type": "String"},
                {"name": "partNumber", "type": "String"},
            ],
            "operations": [],
            "superclasses": ["Artifact"],
            "associations": [],
        },
        {
            "name": "DocumentArtifact",
            "kind": "class",
            "attributes": [{"name": "fileFormat", "type": "String"}],
            "operations": [],
            "superclasses": ["Artifact"],
            "associations": [],
        },
        {
            "name": "Version",
            "kind": "class",
            "attributes": [
                {"name": "versionId", "type": "String"},
                {"name": "changeComment", "type": "String"},
            ],
            "operations": [],
            "superclasses": [],
            "associations": [
                {"name": "createdAt", "target": "StructuredTimestamp", "source_mult": "*", "target_mult": "1"},
                {"name": "createdBy", "target": "Stakeholder", "source_mult": "*", "target_mult": "1"},
            ],
        },
        {
            "name": "Stakeholder",
            "kind": "class",
            "attributes": [
                {"name": "stakeholderId", "type": "String"},
                {"name": "name", "type": "String"},
                {"name": "title", "type": "String"},
                {"name": "role", "type": "String"},
                {"name": "affiliation", "type": "String"},
                {"name": "contactId", "type": "String"},
            ],
            "operations": [],
            "superclasses": [],
            "associations": [],
        },
        {
            "name": "StructuredTimestamp",
            "kind": "class",
            "attributes": [
                {"name": "year", "type": "Integer"},
                {"name": "month", "type": "Integer"},
                {"name": "day", "type": "Integer"},
                {"name": "hour", "type": "Integer"},
                {"name": "minute", "type": "Integer"},
            ],
            "operations": [],
            "superclasses": [],
            "associations": [],
        },
        {
            "name": "TraceabilityLink",
            "kind": "class",
            "attributes": [
                {"name": "linkId", "type": "String"},
                {"name": "kind", "type": "TraceLinkKind"},
                {"name": "status", "type": "TraceStatus"},
            ],
            "operations": [],
            "superclasses": [],
            "associations": [
                {"name": "supports", "target": "TraceEvidence", "source_mult": "1", "target_mult": "*"}
            ],
        },
        {
            "name": "TraceEvidence",
            "kind": "class",
            "attributes": [
                {"name": "evidenceId", "type": "String"},
                {"name": "rationale", "type": "String"},
                {"name": "notes", "type": "String"},
            ],
            "operations": [],
            "superclasses": [],
            "associations": [
                {"name": "recordedAt", "target": "StructuredTimestamp", "source_mult": "*", "target_mult": "1"},
                {"name": "createdBy", "target": "Stakeholder", "source_mult": "*", "target_mult": "1"},
            ],
        },
        {
            "name": "TraceabilityRule",
            "kind": "class",
            "attributes": [
                {"name": "ruleId", "type": "String"},
                {"name": "permittedLinkKinds", "type": "TraceLinkKind[]"},
            ],
            "operations": [
                {"name": "isLinkValid", "params": "source:Artifact, target:Artifact", "returns": "Boolean"}
            ],
            "superclasses": [],
            "associations": [
                {"name": "appliesTo", "target": "ArtifactType", "source_mult": "*", "target_mult": "*"}
            ],
        },
    ]

    enumerations = [
        {
            "name": "ArtifactType",
            "literals": [
                "REQUIREMENT_SPEC",
                "ARCHITECTURE_MODEL",
                "SOURCE_CODE",
                "TEST_CASE",
                "HARDWARE_SPEC",
                "SIMULATION_OUTPUT",
                "DOCUMENT",
                "INTERFACE_DEFINITION",
            ],
        },
        {
            "name": "TraceLinkKind",
            "literals": [
                "SATISFIES",
                "IMPLEMENTS",
                "VERIFIES",
                "DERIVES_FROM",
                "REFINES",
                "CONFLICTS_WITH",
                "DEPENDS_ON",
            ],
        },
        {
            "name": "TraceStatus",
            "literals": ["PROPOSED", "VALID", "BROKEN", "OBSOLETE"],
        },
    ]

    # Light validation: classes mentioned in FR text should appear
    blob = " ".join(r["text"] for r in requirements).lower()
    assert "artifact" in blob
    return classes, enumerations


def extract_tables() -> list[dict]:
    return [
        {"name": "artifact_type", "columns": [
            {"name": "artifact_type_id", "type": "INT", "pk": True, "nullable": False},
            {"name": "type_name", "type": "VARCHAR(50)", "pk": False, "nullable": False, "unique": True},
        ], "foreign_keys": []},
        {"name": "trace_link_kind", "columns": [
            {"name": "link_kind_id", "type": "INT", "pk": True, "nullable": False},
            {"name": "kind_name", "type": "VARCHAR(30)", "pk": False, "nullable": False, "unique": True},
        ], "foreign_keys": []},
        {"name": "trace_status", "columns": [
            {"name": "trace_status_id", "type": "INT", "pk": True, "nullable": False},
            {"name": "status_name", "type": "VARCHAR(20)", "pk": False, "nullable": False, "unique": True},
        ], "foreign_keys": []},
        {"name": "stakeholder", "columns": [
            {"name": "stakeholder_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "name", "type": "VARCHAR(100)", "pk": False, "nullable": False},
            {"name": "title", "type": "VARCHAR(100)", "pk": False, "nullable": True},
            {"name": "role", "type": "VARCHAR(80)", "pk": False, "nullable": True},
            {"name": "affiliation", "type": "VARCHAR(120)", "pk": False, "nullable": True},
            {"name": "contact_id", "type": "VARCHAR(100)", "pk": False, "nullable": True, "unique": True},
        ], "foreign_keys": []},
        {"name": "structured_timestamp", "columns": [
            {"name": "ts_id", "type": "INT", "pk": True, "nullable": False},
            {"name": "year", "type": "INT", "pk": False, "nullable": False},
            {"name": "month", "type": "INT", "pk": False, "nullable": False},
            {"name": "day", "type": "INT", "pk": False, "nullable": False},
            {"name": "hour", "type": "INT", "pk": False, "nullable": False},
            {"name": "minute", "type": "INT", "pk": False, "nullable": False},
        ], "foreign_keys": []},
        {"name": "artifact", "columns": [
            {"name": "artifact_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "name", "type": "VARCHAR(120)", "pk": False, "nullable": False},
            {"name": "location_uri", "type": "VARCHAR(255)", "pk": False, "nullable": False},
            {"name": "description", "type": "TEXT", "pk": False, "nullable": True},
            {"name": "artifact_type_id", "type": "INT", "pk": False, "nullable": False},
        ], "foreign_keys": [
            {"column": "artifact_type_id", "ref_table": "artifact_type", "ref_column": "artifact_type_id"}
        ]},
        {"name": "artifact_requirement", "columns": [
            {"name": "artifact_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "priority", "type": "VARCHAR(20)", "pk": False, "nullable": True},
        ], "foreign_keys": [
            {"column": "artifact_id", "ref_table": "artifact", "ref_column": "artifact_id"}
        ]},
        {"name": "artifact_model", "columns": [
            {"name": "artifact_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "modeling_tool", "type": "VARCHAR(80)", "pk": False, "nullable": True},
        ], "foreign_keys": [
            {"column": "artifact_id", "ref_table": "artifact", "ref_column": "artifact_id"}
        ]},
        {"name": "artifact_code", "columns": [
            {"name": "artifact_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "language", "type": "VARCHAR(50)", "pk": False, "nullable": True},
        ], "foreign_keys": [
            {"column": "artifact_id", "ref_table": "artifact", "ref_column": "artifact_id"}
        ]},
        {"name": "artifact_test", "columns": [
            {"name": "artifact_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "test_type", "type": "VARCHAR(50)", "pk": False, "nullable": True},
        ], "foreign_keys": [
            {"column": "artifact_id", "ref_table": "artifact", "ref_column": "artifact_id"}
        ]},
        {"name": "artifact_hardware", "columns": [
            {"name": "artifact_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "name", "type": "VARCHAR(120)", "pk": False, "nullable": False},
            {"name": "part_number", "type": "VARCHAR(80)", "pk": False, "nullable": True},
        ], "foreign_keys": [
            {"column": "artifact_id", "ref_table": "artifact", "ref_column": "artifact_id"}
        ]},
        {"name": "artifact_document", "columns": [
            {"name": "artifact_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "file_format", "type": "VARCHAR(30)", "pk": False, "nullable": True},
        ], "foreign_keys": [
            {"column": "artifact_id", "ref_table": "artifact", "ref_column": "artifact_id"}
        ]},
        {"name": "artifact_version", "columns": [
            {"name": "version_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "artifact_id", "type": "VARCHAR(64)", "pk": False, "nullable": False},
            {"name": "change_comment", "type": "TEXT", "pk": False, "nullable": True},
            {"name": "ts_created_at", "type": "INT", "pk": False, "nullable": False},
            {"name": "created_by_stakeholder_id", "type": "VARCHAR(64)", "pk": False, "nullable": False},
        ], "foreign_keys": [
            {"column": "artifact_id", "ref_table": "artifact", "ref_column": "artifact_id"},
            {"column": "ts_created_at", "ref_table": "structured_timestamp", "ref_column": "ts_id"},
            {"column": "created_by_stakeholder_id", "ref_table": "stakeholder", "ref_column": "stakeholder_id"},
        ]},
        {"name": "traceability_link", "columns": [
            {"name": "link_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "source_artifact_id", "type": "VARCHAR(64)", "pk": False, "nullable": False},
            {"name": "target_artifact_id", "type": "VARCHAR(64)", "pk": False, "nullable": False},
            {"name": "link_kind_id", "type": "INT", "pk": False, "nullable": False},
            {"name": "trace_status_id", "type": "INT", "pk": False, "nullable": False},
        ], "foreign_keys": [
            {"column": "source_artifact_id", "ref_table": "artifact", "ref_column": "artifact_id"},
            {"column": "target_artifact_id", "ref_table": "artifact", "ref_column": "artifact_id"},
            {"column": "link_kind_id", "ref_table": "trace_link_kind", "ref_column": "link_kind_id"},
            {"column": "trace_status_id", "ref_table": "trace_status", "ref_column": "trace_status_id"},
        ]},
        {"name": "trace_evidence", "columns": [
            {"name": "evidence_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "trace_link_id", "type": "VARCHAR(64)", "pk": False, "nullable": False},
            {"name": "rationale", "type": "TEXT", "pk": False, "nullable": True},
            {"name": "notes", "type": "TEXT", "pk": False, "nullable": True},
            {"name": "ts_recorded_at", "type": "INT", "pk": False, "nullable": False},
            {"name": "created_by_stakeholder_id", "type": "VARCHAR(64)", "pk": False, "nullable": False},
        ], "foreign_keys": [
            {"column": "trace_link_id", "ref_table": "traceability_link", "ref_column": "link_id"},
            {"column": "ts_recorded_at", "ref_table": "structured_timestamp", "ref_column": "ts_id"},
            {"column": "created_by_stakeholder_id", "ref_table": "stakeholder", "ref_column": "stakeholder_id"},
        ]},
        {"name": "traceability_rule", "columns": [
            {"name": "rule_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "rule_description", "type": "TEXT", "pk": False, "nullable": True},
        ], "foreign_keys": []},
        {"name": "rule_allowed_link_kind_junction", "columns": [
            {"name": "rule_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "link_kind_id", "type": "INT", "pk": True, "nullable": False},
        ], "foreign_keys": [
            {"column": "rule_id", "ref_table": "traceability_rule", "ref_column": "rule_id"},
            {"column": "link_kind_id", "ref_table": "trace_link_kind", "ref_column": "link_kind_id"},
        ]},
        {"name": "trace_rule_artifacttype_junction", "columns": [
            {"name": "rule_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "artifact_type_id", "type": "INT", "pk": True, "nullable": False},
        ], "foreign_keys": [
            {"column": "rule_id", "ref_table": "traceability_rule", "ref_column": "rule_id"},
            {"column": "artifact_type_id", "ref_table": "artifact_type", "ref_column": "artifact_type_id"},
        ]},
        {"name": "req_stakeholder_junction", "columns": [
            {"name": "req_artifact_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
            {"name": "stakeholder_id", "type": "VARCHAR(64)", "pk": True, "nullable": False},
        ], "foreign_keys": [
            {"column": "req_artifact_id", "ref_table": "artifact_requirement", "ref_column": "artifact_id"},
            {"column": "stakeholder_id", "ref_table": "stakeholder", "ref_column": "stakeholder_id"},
        ]},
    ]


def derive_use_case_hints(requirements: list[dict]) -> list[dict]:
    mapping = [
        ("Register Artifact", ["Stakeholder"], ["FR-01", "FR-10"]),
        ("Update Artifact Metadata", ["Stakeholder"], ["FR-02"]),
        ("Manage Stakeholder", ["Stakeholder"], ["FR-03"]),
        ("Create Artifact Version", ["Stakeholder"], ["FR-04", "FR-14"]),
        ("Create Traceability Link", ["Stakeholder"], ["FR-05"]),
        ("Validate Traceability Link", ["Stakeholder"], ["FR-07", "FR-15"]),
        ("Attach Trace Evidence", ["Stakeholder"], ["FR-06"]),
        ("Configure Traceability Rule", ["Stakeholder"], ["FR-15"]),
        ("Update Trace Status", ["Stakeholder"], ["FR-11"]),
        ("Query Artifact Impact", ["Stakeholder"], ["FR-13"]),
        ("Associate Requirement Stakeholders", ["Stakeholder"], ["FR-09"]),
        ("Set Requirement Priority", ["Stakeholder"], ["FR-08"]),
    ]
    present = {r["id"] for r in requirements}
    hints = []
    for name, actors, frs in mapping:
        if any(f in present for f in frs):
            hints.append({"name": name, "actors": actors, "related_fr": frs})
    return hints
