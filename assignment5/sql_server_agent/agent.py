# -*- coding: utf-8 -*-
"""SQL Server Agent — consume the Coding Agent's DDL and instantiate empty tables."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from channel.bus import CODE, TOPIC_DDL, TOPIC_SQL_RESULT, consume, log, publish, write_json
from sql_server_agent.executor import execute_sqlite, try_sql_server


class SqlServerAgent:
    name = "sql_server_agent"

    def run(self) -> dict:
        msg = consume(TOPIC_DDL, self.name, expected_sender="coding_agent")
        script = msg["ddl"]
        sql_server = msg["sql_server"]
        (CODE / "mssql").mkdir(parents=True, exist_ok=True)
        (CODE / "mssql" / "schema.mssql.sql").write_text(script, encoding="utf-8")
        log(self.name, f"received DDL for database {sql_server['database']} "
                       f"({script.count('CREATE TABLE')} CREATE TABLE statements)")

        result = try_sql_server(sql_server, script)
        if result is None:
            log(self.name, "SQL Server not reachable (no ODBC connection). "
                           "Executing the same empty-table script on the verification engine.")
            db_path = CODE / "mssql" / f"{sql_server['database']}.db"
            result = execute_sqlite(script, db_path)
            (CODE / "mssql" / "schema.sqlite.sql").write_text(result["translated_sql"], encoding="utf-8")
        empty = all(n == 0 for n in result["row_counts"].values())
        log(self.name, f"engine={result['engine']} tables={len(result['tables'])} all_empty={empty}")
        payload = {
            "source_message_id": msg["message_id"],
            "database": sql_server["database"],
            "engine": result["engine"],
            "tables_created": result["tables"],
            "row_counts": result["row_counts"],
            "all_tables_empty": empty,
            "sqlite_path": result.get("sqlite_path"),
            "target": {
                "server": sql_server["server"],
                "port": sql_server["port"],
                "driver": sql_server["driver"],
            },
        }
        write_json(CODE / "mssql" / "execution_report.json", payload)
        publish(TOPIC_SQL_RESULT, self.name, payload)
        return payload


def main() -> None:
    SqlServerAgent().run()


if __name__ == "__main__":
    main()
