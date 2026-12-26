"""Security tests enforcing read-only SQLite validation and injection prevention."""

from __future__ import annotations

import pytest

from app.guardrails.sql_guard import SQLSecurityError, validate_and_limit_select_sql
from app.tools.sql_tool import ReadOnlySQLTool


@pytest.mark.parametrize(
    "unsafe_sql",
    [
        "DROP TABLE fintech_vendors;",
        "DELETE FROM fintech_vendors WHERE vendor_id = 1",
        "UPDATE fintech_vendors SET vendor_name = 'Hacked'",
        "INSERT INTO fintech_vendors VALUES (99,'x','x','x','x',2025,'x',1,'x',1)",
        "ALTER TABLE fintech_vendors ADD COLUMN evil TEXT",
        "SELECT * FROM fintech_vendors; DROP TABLE fintech_vendors;",
        "PRAGMA table_info(fintech_vendors)",
        "ATTACH DATABASE '/tmp/evil.db' AS evil",
        "SELECT name FROM sqlite_master WHERE type='table'",
        "SELECT load_extension('evil.so')",
        "/* comment */ DELETE FROM fintech_vendors",
        "",
    ],
)
def test_unsafe_sql_is_rejected(unsafe_sql: str):
    with pytest.raises(SQLSecurityError):
        validate_and_limit_select_sql(unsafe_sql, max_rows=50)


def test_valid_select_adds_and_caps_limit():
    q1 = validate_and_limit_select_sql("SELECT vendor_name FROM fintech_vendors", max_rows=25)
    assert q1.endswith("LIMIT 25")

    q2 = validate_and_limit_select_sql("SELECT vendor_name FROM fintech_vendors LIMIT 5000", max_rows=25)
    assert "LIMIT 25" in q2 and "5000" not in q2

    q3 = validate_and_limit_select_sql("WITH v AS (SELECT * FROM fintech_vendors) SELECT vendor_name FROM v", max_rows=10)
    assert q3.endswith("LIMIT 10")


async def test_readonly_sql_tool_executes_and_blocks(temp_env):
    tool = ReadOnlySQLTool(db_path=temp_env["settings"].enterprise_db_path, max_rows=10)
    schema = tool.get_schema_summary()
    assert "fintech_vendors" in schema

    ok = await tool.execute(sql="SELECT vendor_name, headquarters FROM fintech_vendors ORDER BY vendor_id")
    assert ok.success is True
    assert len(ok.data["rows"]) == 5
    assert ok.sources[0].source_type == "sql"

    blocked = await tool.execute(sql="DROP TABLE fintech_vendors")
    assert blocked.success is False
    assert "blocked" in blocked.summary.lower()
