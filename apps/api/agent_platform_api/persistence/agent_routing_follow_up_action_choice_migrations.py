from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class AgentRoutingFollowUpActionChoiceMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute("0095_agent_routing_follow_up_action_choice.up.sql")

    def down(self) -> None:
        """Disposable fixture only; recorded action_choice rounds block this down."""
        self._execute("0095_agent_routing_follow_up_action_choice.down.sql")

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT EXISTS (SELECT 1 FROM pg_constraint WHERE "
                "conrelid='platform_agent.routing_evaluation_follow_ups'::regclass "
                "AND conname='routing_evaluation_follow_ups_kind_check' "
                "AND pg_get_constraintdef(oid) LIKE '%action_choice%')"
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, name: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            connection.execute((self._root / name).read_text(encoding="utf-8"))
