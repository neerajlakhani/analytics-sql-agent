"""Code-enforced SQL safety checks for the agent's run_sql tool.

This is defense in depth, not the only line of defense: run_sql also opens
DuckDB in read-only mode, so even a validation gap here can't mutate data.
"""
import re

FORBIDDEN_KEYWORDS = [
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "ATTACH",
    "DETACH", "COPY", "PRAGMA", "EXPORT", "IMPORT", "CALL", "GRANT",
    "REVOKE", "VACUUM", "TRUNCATE",
]

_FORBIDDEN_PATTERN = re.compile(
    r"\b(" + "|".join(FORBIDDEN_KEYWORDS) + r")\b", re.IGNORECASE
)


class GuardrailError(Exception):
    pass


def validate_select_only(sql: str) -> None:
    stripped = sql.strip().rstrip(";").strip()
    if not stripped:
        raise GuardrailError("Empty SQL query.")

    if ";" in stripped:
        raise GuardrailError(
            "Multiple SQL statements are not allowed. Submit exactly one SELECT query."
        )

    first_word = stripped.split(None, 1)[0].upper()
    if first_word not in ("SELECT", "WITH"):
        raise GuardrailError(
            f"Only SELECT (or WITH ... SELECT) statements are allowed, got: {first_word!r}"
        )

    match = _FORBIDDEN_PATTERN.search(stripped)
    if match:
        raise GuardrailError(
            f"Query contains a forbidden keyword: {match.group(0).upper()}. "
            "Only read-only SELECT queries are allowed."
        )


def enforce_row_limit(sql: str, max_rows: int) -> str:
    stripped = sql.strip().rstrip(";").strip()
    return f"SELECT * FROM ({stripped}) AS _guarded_subquery LIMIT {max_rows}"
