# -*- coding: utf-8 -*-
"""AI Coding Agent — consume the Design Agent payload, emit Python + T-SQL, talk to SQL Server Agent."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from channel.bus import (
    CODE,
    ROOT as PROJECT_ROOT,
    TOPIC_CODING,
    TOPIC_DDL,
    TOPIC_DESIGN,
    TOPIC_SQL_RESULT,
    consume,
    log,
    publish,
    write_json,
)
from coding_agent.emit_python import generate_app
from coding_agent.mapping import alignment_errors, build_traceability
from coding_agent.mssql import build_mssql
from coding_agent.verify import run_tests


def _rel(p: Path) -> str:
    return p.resolve().relative_to(PROJECT_ROOT).as_posix()


def _traceability_md(rows: list[dict], alignment: list[str], sql_result: dict) -> str:
    lines = [
        "# Coding Agent traceability report",
        "",
        "requirement ID → Python function → use case ID → database table(s)",
        "",
        "| Requirement | Python function | Owning class | Use case IDs | Use cases | Tables |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(
            f"| {r['requirement_id']} | `{r['python_function']}` | `{r.get('owning_class') or '—'}` | "
            f"{', '.join(r['use_case_ids']) or '—'} | {', '.join(r['use_cases']) or '— (cross-cutting)'} | "
            f"{', '.join(r['tables']) or 'whole schema'} |"
        )
    lines += ["", "## Alignment", ""]
    if alignment:
        lines += [f"- ERROR: {e}" for e in alignment]
    else:
        lines.append("Every functional requirement has a Python function. Every modelled use case has at least one function.")
    lines += ["", "## SQL Server Agent", "",
              f"- Database: `{sql_result.get('database')}`",
              f"- Engine: `{sql_result.get('engine')}`",
              f"- Tables created: {len(sql_result.get('tables_created') or [])}",
              f"- All empty: {sql_result.get('all_tables_empty')}", ""]
    return "\n".join(lines) + "\n"


class CodingAgent:
    name = "coding_agent"

    def run(self) -> dict:
        design = consume(TOPIC_DESIGN, self.name, expected_sender="design_agent")
        required = ["requirements", "use_case_model", "table_constraints", "data_description", "sql_server"]
        missing = [k for k in required if k not in design]
        if missing:
            raise RuntimeError(f"Design Agent payload is missing {missing}. Re-run the Design Agent.")
        log(self.name, f"consumed design {design['message_id']} for {design['project']}")

        rows = build_traceability(design)
        errors = alignment_errors(design, rows)
        if errors:
            for e in errors:
                log(self.name, f"mapping error: {e}")
            raise RuntimeError("Mapping failed:\n" + "\n".join(errors))
        log(self.name, f"alignment ok: {len(rows)} functions for "
                       f"{sum(1 for r in design['requirements'] if r['id'].startswith('FR-'))} FRs, "
                       f"{len(design['use_case_model']['use_cases'])} use cases covered")

        CODE.mkdir(parents=True, exist_ok=True)
        ddl = build_mssql(design)
        (CODE / "schema.mssql.sql").write_text(ddl, encoding="utf-8")
        n_tables = ddl.count("CREATE TABLE")
        log(self.name, f"generated T-SQL DDL with {n_tables} CREATE TABLE statements")

        pkg = generate_app(design, CODE)
        log(self.name, f"generated Python package at {_rel(pkg)} ({len(rows)} requirement functions)")

        publish(TOPIC_DDL, self.name, {
            "to": ["sql_server_agent"],
            "source_message_id": design["message_id"],
            "sql_server": design["sql_server"],
            "ddl": ddl,
            "table_count": n_tables,
        })
        from sql_server_agent.agent import SqlServerAgent
        log(self.name, "orchestrating SQL Server Agent to execute the DDL and create empty tables")
        SqlServerAgent().run()
        sql_result = consume(TOPIC_SQL_RESULT, self.name, expected_sender="sql_server_agent")
        log(self.name, f"SQL Server Agent created {len(sql_result['tables_created'])} empty tables "
                       f"(engine={sql_result['engine']})")

        verification = []
        if sql_result.get("sqlite_path"):
            verification = run_tests(pkg, sql_result["sqlite_path"], design["enumerations"])
        passed = sum(v["passed"] for v in verification)
        log(self.name, f"function verification: {passed}/{len(verification)} checks passed")
        for v in verification:
            if not v["passed"]:
                log(self.name, f"FAILED {v['check']} ({v['requirement']}): {v['detail']}")

        write_json(CODE / "traceability.json", {"rows": rows, "alignment_errors": errors})
        (CODE / "TRACEABILITY.md").write_text(_traceability_md(rows, errors, sql_result), encoding="utf-8")
        write_json(CODE / "verification.json", verification)

        artifacts = {
            "python_package": _rel(pkg),
            "mssql_ddl": _rel(CODE / "schema.mssql.sql"),
            "traceability": _rel(CODE / "TRACEABILITY.md"),
            "verification": _rel(CODE / "verification.json"),
        }
        publish(TOPIC_CODING, self.name, {
            "project": design["project"],
            "inputs": [design["message_id"], sql_result["message_id"]],
            "functions": [r["python_function"] for r in rows],
            "sql_engine": sql_result["engine"],
            "tables_created": sql_result["tables_created"],
            "verification_passed": f"{passed}/{len(verification)}",
            "artifacts": artifacts,
        })
        log(self.name, "coding complete")
        return artifacts


def main() -> None:
    CodingAgent().run()


if __name__ == "__main__":
    main()
