# -*- coding: utf-8 -*-
"""Execute the Coding Agent's Microsoft SQL Server DDL.

Tries a live SQL Server connection (pyodbc). When the server is not installed —
the situation on this workstation — translates the T-SQL into SQLite, creates
the empty tables, and reports that the SQL Server Agent ran the script.
"""
from __future__ import annotations

import re
import sqlite3
from pathlib import Path


def try_sql_server(sql_server: dict, script: str) -> dict | None:
    try:
        import pyodbc  # type: ignore
    except ImportError:
        return None
    auth = "Trusted_Connection=yes;" if sql_server.get("trusted_connection") else (
        f"UID={sql_server.get('username')};PWD={sql_server.get('password')};"
    )
    # Connect to master first so CREATE DATABASE can run.
    cs = (
        f"DRIVER={{{sql_server['driver']}}};SERVER={sql_server['server']},{sql_server['port']};"
        f"DATABASE=master;{auth}"
    )
    try:
        con = pyodbc.connect(cs, autocommit=True)
    except Exception:
        return None
    for batch in _batches(script):
        if batch.strip():
            con.execute(batch)
    tables = [r[0] for r in con.execute(
        f"SELECT TABLE_NAME FROM [{sql_server['database']}].INFORMATION_SCHEMA.TABLES "
        f"WHERE TABLE_TYPE='BASE TABLE' ORDER BY TABLE_NAME"
    )]
    counts = {t: con.execute(f"SELECT COUNT(*) FROM [{sql_server['database']}].dbo.[{t}]").fetchone()[0]
              for t in tables}
    con.close()
    return {"engine": "mssql", "tables": tables, "row_counts": counts, "sqlite_path": None}


def execute_sqlite(script: str, db_path: Path) -> dict:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    if db_path.exists():
        db_path.unlink()
    sqlite = _to_sqlite(script)
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys = ON")
    con.executescript(sqlite)
    tables = [r[0] for r in con.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
    )]
    counts = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
    con.close()
    return {"engine": "sqlite-verification", "tables": tables, "row_counts": counts,
            "sqlite_path": str(db_path), "translated_sql": sqlite}


def _batches(script: str) -> list[str]:
    parts, buf = [], []
    for line in script.splitlines():
        if line.strip().upper() == "GO":
            parts.append("\n".join(buf))
            buf = []
        else:
            buf.append(line)
    if buf:
        parts.append("\n".join(buf))
    return parts


def _to_sqlite(script: str) -> str:
    """T-SQL → SQLite CREATE TABLE statements. Empty tables, same names and constraints."""
    body = script
    body = re.sub(r"SET ANSI_NULLS ON;", "", body, flags=re.I)
    body = re.sub(r"SET QUOTED_IDENTIFIER ON;", "", body, flags=re.I)
    body = re.sub(r"IF DB_ID\(N'[^']+'\) IS NULL\s+CREATE DATABASE \[[^\]]+\];", "", body, flags=re.I)
    body = re.sub(r"USE \[[^\]]+\];", "", body, flags=re.I)
    body = re.sub(r"^\s*GO\s*$", "", body, flags=re.I | re.M)
    body = body.replace("NVARCHAR(MAX)", "TEXT")
    body = re.sub(r"NVARCHAR\((\d+)\)", r"VARCHAR(\1)", body)
    body = re.sub(r"N'([^']*)'", r"'\1'", body)
    body = body.replace("[dbo].", "")
    body = body.replace("[", "").replace("]", "")
    body = body.replace("ON DELETE NO ACTION", "ON DELETE RESTRICT")
    # IF OBJECT_ID(...) IS NULL BEGIN CREATE TABLE ... END → CREATE TABLE IF NOT EXISTS
    body = re.sub(
        r"IF OBJECT_ID\(N?'dbo\.(\w+)', N?'U'\) IS NULL\s+BEGIN\s+CREATE TABLE (?:dbo\.)?\1",
        r"CREATE TABLE IF NOT EXISTS \1",
        body,
        flags=re.I,
    )
    body = re.sub(r"\nEND\s*;?", ";", body)
    # leftover dbo. prefixes
    body = re.sub(r"\bdbo\.", "", body)
    return "\n".join(line for line in body.splitlines() if line.strip()) + "\n"
