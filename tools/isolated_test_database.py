"""Explicit owned mode for legacy fixed-target tests; never reuse an inherited target."""

from __future__ import annotations

import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from tools.analyst_owned_postgres import USER, OwnedPg, owned_postgres


def owned_mode() -> bool:
    value = os.environ.get("ABP_OWNED_TEST_POSTGRES")
    if value not in (None, "1"):
        raise ValueError("owned_test_mode_invalid")
    return value == "1"


@dataclass(frozen=True)
class OwnedTestDatabase:
    target: OwnedPg
    name: str

    @property
    def dsn(self) -> str:
        return make_conninfo(self.target.dsn, dbname=self.name)

    def validate(self, dsn: str) -> None:
        if conninfo_to_dict(dsn) != conninfo_to_dict(self.dsn):
            raise ValueError("owned_test_database_target_mismatch")

    def docker_exec(self, *, interactive: bool = False) -> list[str]:
        self.target.verify()
        return ["docker", *(["--host", self.target.endpoint] if self.target.endpoint else []),
                "exec", *(["-i"] if interactive else []), self.target.container_id]


@contextmanager
def isolated_test_database(name: str, inherited: str | None) -> Iterator[OwnedTestDatabase | None]:
    if not owned_mode():
        yield None
        return
    if inherited is not None:
        raise ValueError("owned_test_database_rejects_inherited_target")
    if not re.fullmatch(
        r"model_(?:form_v2|menu_v1)_test_[a-f0-9]{32}|model_probe_click_20261010|"
        r"security_(?:directory|maintenance)_test", name,
    ):
        raise ValueError("owned_test_database_name_invalid")
    with owned_postgres() as target:
        with psycopg.connect(target.dsn, autocommit=True) as connection:
            connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        value = OwnedTestDatabase(target, name)
        with psycopg.connect(value.dsn) as connection:
            assert connection.execute(
                "SELECT current_database(),current_user,"
                "(SELECT count(*) FROM pg_namespace WHERE nspname LIKE 'platform_%')"
            ).fetchone() == (name, USER, 0)
        yield value
        # The outer helper proves ownership again before stopping only its new container/volume.
