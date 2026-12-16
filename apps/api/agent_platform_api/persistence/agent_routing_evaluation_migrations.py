from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentRoutingEvaluationMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0083_agent_routing_evaluation.up.sql")
        self._execute("0088_agent_routing_follow_up.up.sql")
        self._execute("0167_routing_evaluation_case_limit.up.sql")

    def down(self) -> None:
        """Disposable fixture only; operational rollback retains evaluation evidence."""
        self._execute("0167_routing_evaluation_case_limit.down.sql")
        self._execute("0088_agent_routing_follow_up.down.sql")
        self._execute("0083_agent_routing_evaluation.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass(%s) IS NOT NULL", ("platform_agent.routing_evaluation_runs",)
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
