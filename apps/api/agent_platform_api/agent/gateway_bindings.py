"""Gateway tool bindings derived from the database, and the quiet-moment predicate for a restart.

Local deployment only: the Gateway reads its bindings at start, so the launcher regenerates them
when the set of configured agent capabilities changes and no dispatch is in flight.
"""

from typing import Any

BINDING_SQL = (
    "SELECT DISTINCT c.publication_id,c.capability_version,"
    "lower(cand.payload->'declaration'->>'kind') "
    "FROM platform_agent.runtime_configurations rc "
    "JOIN platform_agent.version_capabilities c ON c.version_id=rc.agent_version_id "
    "JOIN platform_publication.candidates cand ON cand.id=c.candidate_id"
)
IN_FLIGHT_WINDOW_SECONDS = 120
IN_FLIGHT_SQL = (
    "SELECT (SELECT count(*) FROM platform_agent.invocations i "
    "LEFT JOIN platform_agent.query_receipts r ON r.invocation_id=i.id "
    "WHERE r.invocation_id IS NULL "
    "AND (i.payload->>'created_at')::timestamptz > now() - make_interval(secs => %s))"
    "+(SELECT count(*) FROM platform_agent.action_confirmations c "
    "LEFT JOIN platform_agent.action_executions e ON e.invocation_id=c.id "
    "LEFT JOIN platform_agent.enterprise_action_executions ee ON ee.invocation_id=c.id "
    "WHERE e.id IS NULL AND ee.id IS NULL "
    "AND (c.payload->>'created_at')::timestamptz > now() - make_interval(secs => %s))"
)
_MODES = {"query": "query", "action": "action"}


def bindings_from_rows(rows: list[tuple[Any, Any, Any]]) -> list[dict[str, str]]:
    """Stable, de-duplicated Gateway bindings; an unknown kind is an error, never a guess."""
    found: dict[tuple[str, str], str] = {}
    for publication, version, kind in rows:
        mode = _MODES.get(str(kind))
        if mode is None:
            raise ValueError("gateway_binding_kind_unknown")
        key = (str(publication), str(version))
        if found.setdefault(key, mode) != mode:
            raise ValueError("gateway_binding_mode_conflict")
    return [
        {
            "capability_id": publication,
            "capability_version": version,
            "mode": mode,
            "tool": f"platform_{mode}",
        }
        for (publication, version), mode in sorted(found.items())
    ]


def binding_set(connection: Any) -> list[dict[str, str]]:
    connection.execute("SET TRANSACTION READ ONLY")
    return bindings_from_rows(connection.execute(BINDING_SQL).fetchall())


def dispatch_in_flight(connection: Any) -> bool:
    """True while an admitted, unfinished Query or Action dispatch could still be running."""
    connection.execute("SET TRANSACTION READ ONLY")
    present = connection.execute(
        "SELECT to_regclass('platform_agent.enterprise_action_executions') IS NOT NULL"
    ).fetchone()
    statement = (
        IN_FLIGHT_SQL
        if present and present[0]
        else IN_FLIGHT_SQL.replace(
            "LEFT JOIN platform_agent.enterprise_action_executions ee ON ee.invocation_id=c.id ", ""
        ).replace(" AND ee.id IS NULL", "")
    )
    row = connection.execute(
        statement, (IN_FLIGHT_WINDOW_SECONDS, IN_FLIGHT_WINDOW_SECONDS)
    ).fetchone()
    return bool(row and row[0])
