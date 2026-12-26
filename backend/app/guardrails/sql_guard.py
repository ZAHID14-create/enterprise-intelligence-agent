"""Strict SQL validation guardrail using sqlparse for read-only SQLite execution."""

from __future__ import annotations

import re

import sqlparse
from sqlparse import tokens as T

_FORBIDDEN_KEYWORDS = frozenset(
    {
        "INSERT",
        "UPDATE",
        "DELETE",
        "DROP",
        "ALTER",
        "CREATE",
        "REPLACE",
        "TRUNCATE",
        "ATTACH",
        "DETACH",
        "VACUUM",
        "REINDEX",
        "PRAGMA",
        "BEGIN",
        "COMMIT",
        "ROLLBACK",
        "SAVEPOINT",
        "RELEASE",
        "GRANT",
        "REVOKE",
        "EXEC",
        "EXECUTE",
        "LOAD_EXTENSION",
    }
)

_FORBIDDEN_IDENTIFIERS = (
    re.compile(r"\bload_extension\s*\(", re.IGNORECASE),
    re.compile(r"\bsqlite_master\b", re.IGNORECASE),
    re.compile(r"\bsqlite_temp_master\b", re.IGNORECASE),
    re.compile(r"\bsqlite_schema\b", re.IGNORECASE),
    re.compile(r"\battach\s+database\b", re.IGNORECASE),
    re.compile(r"\bpragma\b", re.IGNORECASE),
)


class SQLSecurityError(ValueError):
    """Raised when a SQL query violates read-only or safety policy."""


def _strip_comments(sql: str) -> str:
    """Remove SQL line and block comments before safety checks."""
    return sqlparse.format(sql, strip_comments=True).strip()


def validate_and_limit_select_sql(sql: str, max_rows: int = 100) -> str:
    """Validate that sql is a single read-only SELECT/WITH query and enforce a LIMIT.

    Raises SQLSecurityError if any unsafe construct is detected.
    """
    if not sql or not isinstance(sql, str):
        raise SQLSecurityError("SQL query must be a non-empty string.")

    cleaned = _strip_comments(sql)
    if not cleaned:
        raise SQLSecurityError("SQL query is empty after removing comments.")

    # Reject raw semicolons in the middle (multi-statement injection attempts)
    without_trailing = cleaned.rstrip().rstrip(";").strip()
    if ";" in without_trailing:
        raise SQLSecurityError("Multiple SQL statements are not permitted.")

    parsed = sqlparse.parse(without_trailing)
    if len(parsed) != 1:
        raise SQLSecurityError("Exactly one SQL statement is permitted.")

    stmt = parsed[0]
    stmt_type = stmt.get_type().upper()
    if stmt_type != "SELECT":
        # Allow read-only CTEs beginning with WITH ... SELECT
        first_token = next(
            (tok for tok in stmt.tokens if not tok.is_whitespace), None
        )
        if not (first_token and first_token.normalized.upper() == "WITH"):
            raise SQLSecurityError(
                f"Only read-only SELECT statements are permitted (got: {stmt_type or 'UNKNOWN'})."
            )

    # Walk every token (recursively) to reject forbidden DDL/DML/PRAGMA keywords
    for token in stmt.flatten():
        if token.ttype in (T.Keyword, T.Keyword.DML, T.Keyword.DDL, T.Keyword.CTE):
            kw = token.normalized.upper()
            if kw in _FORBIDDEN_KEYWORDS:
                raise SQLSecurityError(f"Forbidden SQL keyword detected: {kw}")
        if token.ttype in (T.Name, T.Name.Builtin) and token.normalized.upper() == "LOAD_EXTENSION":
            raise SQLSecurityError("SQLite load_extension is forbidden.")

    # Extra regex defense-in-depth on non-literal SQL text
    for pattern in _FORBIDDEN_IDENTIFIERS:
        if pattern.search(without_trailing):
            raise SQLSecurityError("Forbidden SQLite system identifier or function detected.")

    # Enforce safe LIMIT cap
    limit_match = re.search(r"\bLIMIT\s+(\d+)\b", without_trailing, flags=re.IGNORECASE)
    if limit_match:
        requested = int(limit_match.group(1))
        if requested > max_rows:
            without_trailing = re.sub(
                r"\bLIMIT\s+\d+\b",
                f"LIMIT {max_rows}",
                without_trailing,
                count=1,
                flags=re.IGNORECASE,
            )
    else:
        without_trailing = f"{without_trailing} LIMIT {max_rows}"

    return without_trailing
