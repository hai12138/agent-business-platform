"""The platform has one environment: TEST stays the stored value, PROD can no longer exist."""

from datetime import UTC, datetime
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.capability.egress import EgressRequest
from agent_platform_api.environment import SINGLE_ENVIRONMENT
from agent_platform_api.release_governance.domain import (
    Capture,
    Channel,
    CreateChannel,
)

STORED_CHANNEL = {
    "id": str(uuid4()),
    "agent_id": str(uuid4()),
    "environment": "TEST",
    "owner_id": str(uuid4()),
    "revision": 3,
    "configuration": {
        "name": "网页端",
        "settings": {"kind": "web"},
        "audience_user_ids": [str(uuid4())],
        "callback_url": None,
    },
    "enabled": True,
    "deployment_id": str(uuid4()),
    "verification_checks": [],
    "verified_configuration_hash": None,
    "created_at": datetime(2026, 12, 1, tzinfo=UTC).isoformat(),
    "changed_at": datetime(2026, 12, 2, tzinfo=UTC).isoformat(),
}


def test_the_single_value_is_test() -> None:
    assert SINGLE_ENVIRONMENT == "TEST"


def test_a_stored_record_hashes_the_same_through_the_model() -> None:
    channel = Channel.model_validate(STORED_CHANNEL)
    dumped = channel.model_dump(mode="json")
    assert dumped["environment"] == "TEST"
    assert snapshot_hash(dumped) == snapshot_hash(
        Channel.model_validate(dumped).model_dump(mode="json")
    )


def test_prod_is_rejected_and_requests_default_to_test() -> None:
    with pytest.raises(ValidationError):
        Channel.model_validate({**STORED_CHANNEL, "environment": "PROD"})
    configuration = STORED_CHANNEL["configuration"]
    assert (
        CreateChannel.model_validate(
            {
                "agent_id": str(uuid4()),
                "configuration": configuration,
                "idempotency_key": str(uuid4()),
                "reason": "r",
                "confirmed": True,
            }
        ).environment
        == "TEST"
    )
    with pytest.raises(ValidationError):
        CreateChannel.model_validate(
            {
                "agent_id": str(uuid4()),
                "environment": "PROD",
                "configuration": configuration,
                "idempotency_key": str(uuid4()),
                "reason": "r",
                "confirmed": True,
            }
        )
    with pytest.raises(ValidationError):
        Capture.model_validate(
            {
                "configuration_id": str(uuid4()),
                "expected_configuration_revision": 1,
                "expected_availability_revision": 1,
                "environment": "PROD",
                "idempotency_key": str(uuid4()),
                "reason": "r",
                "confirmed": True,
            }
        )
    assert (
        "environment" in EgressRequest.model_fields
        and EgressRequest.model_fields["environment"].default == "TEST"
    )


# -- migration 0149 --------------------------------------------------------------------------------
import psycopg  # noqa: E402
from test_access_postgres import DSN  # noqa: E402
from test_access_postgres import database as database  # noqa: E402,F401

from agent_platform_api.persistence.migrations import MIGRATION_ROOT  # noqa: E402

UP = (MIGRATION_ROOT / "0149_single_environment.up.sql").read_text(encoding="utf-8")
DOWN = (MIGRATION_ROOT / "0149_single_environment.down.sql").read_text(encoding="utf-8")
TABLES = (
    ("platform_integration", "bindings"),
    ("platform_model_governance", "registry"),
    ("platform_model_governance", "policy"),
    ("platform_content", "file"),
    ("platform_content", "command_receipt"),
    ("platform_content", "asset"),
    ("platform_release", "candidate"),
    ("platform_release", "deployment"),
    ("platform_release", "channel"),
)


@pytest.mark.integration
@pytest.mark.skipif(DSN is None, reason="isolated DB required")
def test_migration_0149_up_down_up_closes_and_reopens_the_environment_checks(
    database: str,  # noqa: F811
) -> None:
    with psycopg.connect(database, autocommit=True) as c:
        for schema, table in TABLES:
            c.execute(f"CREATE SCHEMA IF NOT EXISTS {schema}")
            c.execute(
                f"CREATE TABLE {schema}.{table} (id int, environment text NOT NULL "
                f"CONSTRAINT {table}_environment_check CHECK (environment IN ('TEST','PROD')))"
            )
        try:
            c.execute("INSERT INTO platform_release.channel VALUES (1, 'PROD')")
            with pytest.raises(
                psycopg.Error,
                match="environment other than TEST exists in platform_release.channel",
            ):
                c.execute(UP)  # the guard refuses while a PROD row exists
            c.execute("DELETE FROM platform_release.channel")
            c.execute(UP)
            for schema, table in TABLES:
                with pytest.raises(psycopg.errors.CheckViolation):
                    c.execute(f"INSERT INTO {schema}.{table} VALUES (1, 'PROD')")
                c.execute(f"INSERT INTO {schema}.{table} VALUES (1, 'TEST')")
            names = {
                (row[0], row[1])
                for row in c.execute(
                    "SELECT conrelid::regclass::text, conname FROM pg_constraint "
                    "WHERE conname LIKE '%_environment_check' AND contype = 'c' "
                    "AND pg_get_constraintdef(oid) = $$CHECK ((environment = 'TEST'::text))$$"
                )
            }
            assert names == {
                (f"{schema}.{table}", f"{table}_environment_check") for schema, table in TABLES
            }
            c.execute(DOWN)
            for schema, table in TABLES:
                c.execute(f"INSERT INTO {schema}.{table} VALUES (2, 'PROD')")
                c.execute(f"DELETE FROM {schema}.{table} WHERE environment = 'PROD'")
            c.execute(UP)
            with pytest.raises(psycopg.errors.CheckViolation):
                c.execute("INSERT INTO platform_release.candidate VALUES (3, 'PROD')")
        finally:
            for schema, table in TABLES:
                c.execute(f"DROP TABLE IF EXISTS {schema}.{table}")
