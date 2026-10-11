from pathlib import Path

import psycopg

from .migrations import MIGRATION_ROOT


class InstallationAdminMigrationRunner:
    """Explicit reviewed 0070 only; never loaded by API startup."""

    def __init__(self, dsn: str, root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, root

    def up(self) -> None:
        with psycopg.connect(self.dsn) as c:
            c.execute((self.root / "0070_installation_admin.up.sql").read_text())

    def down(self) -> None:
        with psycopg.connect(self.dsn) as c:
            c.execute((self.root / "0070_installation_admin.down.sql").read_text())
