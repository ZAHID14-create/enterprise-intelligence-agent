"""Read-only SQLite querying tool with strict sqlparse validation and timeout."""

from __future__ import annotations

import asyncio
import sqlite3
import time
from pathlib import Path
from typing import Any
from urllib.parse import quote

from app.guardrails.sql_guard import SQLSecurityError, validate_and_limit_select_sql
from app.schemas.research import SourceReference
from app.tools.base import BaseTool, ToolResult


class ReadOnlySQLTool(BaseTool):
    name = "sql_query"
    description = (
        "Executes validated, read-only SELECT queries against the internal enterprise SQLite database "
        "(fintech_vendors, vendor_pricing_tiers, security_certifications, internal_contracts, regulatory_coverage). "
        "Rejects all writes, DDL, PRAGMAs, and multi-statement queries."
    )
    argument_hint = '{"sql": "SELECT vendor_name, headquarters FROM fintech_vendors LIMIT 20"}'

    def __init__(
        self,
        db_path: str,
        max_rows: int = 100,
        timeout_seconds: int = 5,
    ) -> None:
        self.db_path = str(Path(db_path).resolve())
        self.max_rows = max_rows
        self.timeout_seconds = timeout_seconds

    def _open_readonly(self) -> sqlite3.Connection:
        # URI read-only mode enforces OS/SQLite-level write rejection as defense in depth
        uri_path = quote(self.db_path.replace("\\", "/"), safe="/:")
        conn = sqlite3.connect(f"file:{uri_path}?mode=ro", uri=True, timeout=self.timeout_seconds)
        conn.row_factory = sqlite3.Row
        deadline = time.monotonic() + self.timeout_seconds

        def _check_timeout() -> int:
            return 1 if time.monotonic() > deadline else 0

        conn.set_progress_handler(_check_timeout, 1000)
        return conn

    def get_schema_summary(self) -> dict[str, list[str]]:
        """Inspect permitted user table schemas without exposing internal sqlite tables."""
        conn = self._open_readonly()
        try:
            tables = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ).fetchall()
            schema: dict[str, list[str]] = {}
            for row in tables:
                tname = row["name"]
                cols = conn.execute(f"PRAGMA table_info({tname})").fetchall()
                schema[tname] = [f"{c['name']} ({c['type']})" for c in cols]
            return schema
        finally:
            conn.close()

    def _execute_sync(self, sql: str) -> tuple[str, list[str], list[dict[str, Any]]]:
        safe_sql = validate_and_limit_select_sql(sql, max_rows=self.max_rows)
        conn = self._open_readonly()
        try:
            cur = conn.execute(safe_sql)
            columns = [desc[0] for desc in (cur.description or [])]
            rows = [dict(r) for r in cur.fetchmany(self.max_rows)]
            return safe_sql, columns, rows
        finally:
            conn.close()

    async def execute(self, **kwargs: Any) -> ToolResult:
        raw_sql = str(kwargs.get("sql", "")).strip()
        if not raw_sql:
            return ToolResult(
                tool_name=self.name,
                success=False,
                summary="SQL tool requires a non-empty 'sql' SELECT query.",
                error="Missing 'sql' argument.",
            )

        try:
            safe_sql, columns, rows = await asyncio.to_thread(self._execute_sync, raw_sql)
        except SQLSecurityError as exc:
            return ToolResult(
                tool_name=self.name,
                success=False,
                summary=f"SQL query blocked by security policy: {exc}",
                error=str(exc),
            )
        except sqlite3.OperationalError as exc:
            return ToolResult(
                tool_name=self.name,
                success=False,
                summary=f"SQL execution failed: {exc}",
                error=str(exc),
            )

        snippet_lines = [f"Query: {safe_sql}", f"Columns: {', '.join(columns)} ({len(rows)} row(s))"]
        for row in rows[:15]:
            snippet_lines.append(" | ".join(f"{k}={v}" for k, v in row.items()))

        source = SourceReference(
            source_id="sql_pending_1",
            source_type="sql",
            title=f"Internal SQLite Query ({len(rows)} row{'s' if len(rows) != 1 else ''})",
            sql_query=safe_sql,
            snippet="\n".join(snippet_lines)[:1500],
        )

        return ToolResult(
            tool_name=self.name,
            success=True,
            summary=f"Executed read-only SQL returning {len(rows)} row(s).",
            data={"sql": safe_sql, "columns": columns, "rows": rows},
            sources=[source],
        )
