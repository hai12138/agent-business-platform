from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class RuntimeMigrationRunner:
    def __init__(self, dsn: str, migration_root: Path = MIGRATION_ROOT) -> None:
        self._dsn, self._root = dsn, migration_root

    def up(self) -> None:
        self._execute(
            "0008_workflow_runtime.up.sql",
            "0009_runtime_fact_guards.up.sql",
            "0010_human_task_facts.up.sql",
            "0011_task_commands.up.sql",
            "0012_runtime_event_context.up.sql",
            "0013_runtime_diagnostics.up.sql",
        )

    def down(self) -> None:
        """Disposable isolated tests only; operational rollback retains Runtime facts."""
        if self.is_applied():
            self._execute(
                "0013_runtime_diagnostics.down.sql",
                "0012_runtime_event_context.down.sql",
                "0011_task_commands.down.sql",
                "0010_human_task_facts.down.sql",
                "0009_runtime_fact_guards.down.sql",
                "0008_workflow_runtime.down.sql",
            )

    def is_applied(self) -> bool:
        with psycopg.connect(self._dsn) as connection:
            row = connection.execute(
                "SELECT to_regclass(%s) IS NOT NULL", ("platform_runtime.commands",)
            ).fetchone()
        return bool(row and row[0])

    def _execute(self, *names: str) -> None:
        with psycopg.connect(self._dsn) as connection:
            for name in names:
                connection.execute((self._root / name).read_text(encoding="utf-8"))
