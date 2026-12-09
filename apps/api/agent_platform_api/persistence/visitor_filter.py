"""System visitor users own visitor conversations; they are never a person in any listing."""

from typing import Any


def visitor_schema_present(connection: Any) -> bool:
    row = connection.execute("SELECT to_regclass('platform_visitor.system_users')").fetchone()
    if row is None:
        return False
    value = next(iter(row.values())) if isinstance(row, dict) else row[0]
    return value is not None


def not_system_visitor(connection: Any, column: str) -> str:
    """SQL condition excluding system visitor users (TRUE without the visitor schema)."""
    if not visitor_schema_present(connection):
        return "TRUE"
    return (
        "NOT EXISTS (SELECT 1 FROM platform_visitor.system_users sv "
        f"WHERE sv.platform_user_id = {column})"
    )
