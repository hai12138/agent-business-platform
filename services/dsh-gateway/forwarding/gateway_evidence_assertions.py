"""Real PostgreSQL compatibility and closed-pin checks for retained Gateway evidence."""

from typing import Literal

import psycopg
import pytest
from agent_platform_api.dsh.profile import DshGatewayProfile
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from psycopg import sql
from test_platform_integration import configured_gateway_profile


def assert_retained_target_migration(dsn: str, kind: Literal["query", "action"]) -> None:
    table, migration = {
        "query": ("runtime_test_results", "0046_runtime_evidence_linux_target"),
        "action": ("runtime_action_test_deliveries", "0047_action_test_linux_target"),
    }[kind]
    target = sql.Identifier("platform_agent", table)
    with psycopg.connect(dsn) as connection:
        before = connection.execute(sql.SQL("SELECT payload FROM {}").format(target)).fetchall()
        assert before
        connection.execute((MIGRATION_ROOT / f"{migration}.up.sql").read_text(encoding="utf-8"))
        assert (
            connection.execute(sql.SQL("SELECT payload FROM {}").format(target)).fetchall()
            == before
        )
        down = (MIGRATION_ROOT / f"{migration}.down.sql").read_text(encoding="utf-8")
        if configured_gateway_profile() is DshGatewayProfile.PLATFORM_FORWARDING_LINUX:
            with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
                connection.execute(down)
        else:
            connection.execute(down)
            connection.execute((MIGRATION_ROOT / f"{migration}.up.sql").read_text(encoding="utf-8"))
        assert (
            connection.execute(sql.SQL("SELECT payload FROM {}").format(target)).fetchall()
            == before
        )
        # Copy constraints, but no immutable-row triggers: rejection must come from SQL admission.
        connection.execute(
            sql.SQL(
                "CREATE TEMP TABLE target_pin_probe (LIKE {} INCLUDING CONSTRAINTS) ON COMMIT DROP"
            ).format(target)
        )
        connection.execute(sql.SQL("INSERT INTO target_pin_probe SELECT * FROM {}").format(target))
        for replacement in ('"' + "0" * 64 + '"', "null"):
            with pytest.raises(psycopg.errors.CheckViolation), connection.transaction():
                connection.execute(
                    "UPDATE target_pin_probe SET payload=jsonb_set("
                    "payload,'{gateway_payload_sha256}',%s::jsonb)",
                    (replacement,),
                )
