"""Fresh explicitly named database only; real PG, synthetic identities and transport."""

import os
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from test_connection_provider_postgres import ConnectionCase
from test_model_credentials_postgres import provision
from tools.isolated_test_database import OwnedTestDatabase, isolated_test_database, owned_mode

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner
from agent_platform_api.provider_execution.manual_probe import ManualConnectionProbe
from agent_platform_api.provider_execution.probe_confirmation import (
    ConfirmConnectionProbe,
    ConnectionProbePolicy,
)

pytest_plugins = ("test_connection_provider_postgres",)
DSN = os.environ.get("MODEL_PROBE_TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    DSN is None and not owned_mode(), reason="fresh model-probe database required"
)


@pytest.fixture
def probe_database() -> Iterator[OwnedTestDatabase | None]:
    with isolated_test_database("model_probe_click_20261010", DSN) as target:
        yield target


@pytest.fixture
def database(probe_database: OwnedTestDatabase | None) -> Iterator[str]:
    dsn = probe_database.dsn if probe_database is not None else DSN
    assert dsn is not None
    if probe_database is not None:
        probe_database.validate(dsn)
    else:
        assert dsn is not None
        target = conninfo_to_dict(dsn)
        assert set(target) == {"host", "port", "dbname", "user", "password"}
        assert (target["host"], target["port"], target["user"]) == (
            "127.0.0.1",
            "55433",
            "s1_identity_test",
        )
        assert target["dbname"] == "model_probe_click_20261010"
    assert not any(name.startswith("PG") for name in os.environ)
    with psycopg.connect(dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM information_schema.schemata WHERE schema_name LIKE 'platform_%'"
        ).fetchone() == (0,)
    runners: list[
        MigrationRunner | OrganizationMigrationRunner | RoleMigrationRunner | AccessMigrationRunner
    ] = [
        MigrationRunner(dsn),
        OrganizationMigrationRunner(dsn),
        RoleMigrationRunner(dsn),
        AccessMigrationRunner(dsn),
    ]
    for runner in runners:
        runner.up()
    try:
        yield dsn
    finally:
        for runner in reversed(runners):
            runner.down()


def configured(case: ConnectionCase):
    old = case.ledger.admission
    policy = ConnectionProbePolicy(
        id=uuid4(),
        provider_name=old.provider_name,
        endpoint=old.configuration.endpoint,
        provider=old.configuration.evidence.provider,
        destination=old.configuration.evidence.destination,
        budget=ResourceReference(resource_id=uuid4(), version="synthetic-approved-1"),
        currency=old.configuration.currency,
        max_cost_minor_units=5,
        total_minor_units=10,
        attempt_limit=2,
        deepseek=old.configuration.deepseek,
        allowed_addresses=old.allowed_addresses,
        expires_at=datetime.now(UTC) + timedelta(minutes=5),
        approved_by="synthetic test",
        approval_reference="No real supplier permission",
    )
    probe = ManualConnectionProbe(
        case.ledger.source.source.dsn,
        case.service,
        case.ledger.source.source.secured.access,
        lambda _registry_id: policy,
        case.transport,
    )
    return probe, policy


def command(offer):
    return ConfirmConnectionProbe(
        expected_revision=offer.registry_revision,
        credential_generation=offer.credential_generation,
        offer_hash=snapshot_hash(offer.model_dump(mode="json")),
        idempotency_key=uuid4(),
        confirmed=True,
    )


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
def test_click_commits_once_never_scans_history_and_aggregates_allocations(connection_case):
    case = connection_case
    probe, policy = configured(case)
    registry, actor = case.ledger.source.model.id, case.ledger.source.subject
    historical = case.accept()
    assert case.transport.sent == 0
    offer = probe.offer(registry, actor, uuid4())
    assert case.transport.sent == 0
    cmd = command(offer)
    accepted = probe.confirm(registry, cmd, actor, uuid4())
    probe.thread.join(10)
    assert not probe.thread.is_alive()
    result = case.service.get_test(registry, accepted.id, actor, uuid4())
    assert result.status == "passed" and result.evidence_kind == "synthetic_transport"
    assert case.transport.sent == 1
    assert case.service.get_test(registry, historical.id, actor, uuid4()).status == "accepted"
    assert probe.confirm(registry, cmd, actor, uuid4()).id == accepted.id
    assert case.transport.sent == 1
    second = probe.confirm(registry, command(probe.offer(registry, actor, uuid4())), actor, uuid4())
    probe.thread.join(10)
    assert case.service.get_test(registry, second.id, actor, uuid4()).status == "passed"
    # A10: the cumulative attempt/money cap is gone; history never blocks a new confirm.
    third = probe.confirm(registry, command(probe.offer(registry, actor, uuid4())), actor, uuid4())
    probe.thread.join(10)
    assert case.service.get_test(registry, third.id, actor, uuid4()).status == "passed"
    assert case.transport.sent == 3
    with psycopg.connect(case.ledger.source.source.dsn) as connection:
        assert connection.execute(
            "SELECT count(*),sum(total_minor_units) FROM platform_provider_execution.admission "
            "WHERE budget_id=%s",
            (policy.budget.resource_id,),
        ).fetchone() == (3, 15)
    probe.close()


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
def test_rollback_never_dispatches_and_timeout_never_retries(connection_case):
    case = connection_case
    probe, _ = configured(case)
    registry, actor = case.ledger.source.model.id, case.ledger.source.subject
    cmd = command(probe.offer(registry, actor, uuid4()))
    with pytest.raises(RuntimeError, match="rollback"):
        with case.service.repository.transaction():
            probe.confirm(registry, cmd, actor, uuid4())
            raise RuntimeError("synthetic rollback")
    probe.thread.join(10)
    assert case.transport.sent == 0
    case.transport.fail = True
    accepted = probe.confirm(registry, cmd, actor, uuid4())
    probe.thread.join(10)
    result = case.service.get_test(registry, accepted.id, actor, uuid4())
    assert result.status == "unknown" and case.transport.sent == 1
    assert probe.confirm(registry, cmd, actor, uuid4()).id == accepted.id
    assert case.transport.sent == 1
    probe.close()


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
def test_new_key_rebinds_without_snapshot_and_current_permission_is_required(connection_case):
    case = connection_case
    probe, _ = configured(case)
    source = case.ledger.source
    registry, actor = source.model.id, source.subject
    before = probe.offer(registry, actor, uuid4())
    replacement = source.service.provision(
        registry, provision(source, before.registry_revision), actor, uuid4()
    )
    source.service.state(registry, actor, uuid4())
    # Exact model-policy revisions remain mandatory. Re-entry does not silently rewrite them.
    with pytest.raises(CredentialError, match="unconfigured"):
        probe.offer(registry, actor, uuid4())
    saved = probe.metadata.get("policy", before.policy_id)
    source.source.service.save(
        saved.configuration.model_copy(
            update={
                "bindings": {
                    "business_modeling": ResourceReference(
                        resource_id=registry, version=str(replacement.registry_revision)
                    )
                }
            }
        ),
        "Synthetic exact-revision update",
        actor,
        uuid4(),
        saved.id,
        saved.revision,
    )
    after = probe.offer(registry, actor, uuid4())
    assert after.credential_generation != before.credential_generation
    assert after.operator_policy_hash == before.operator_policy_hash
    with pytest.raises(CredentialError, match="conflict"):
        probe.confirm(registry, command(before), actor, uuid4())
    assert case.transport.sent == 0
    source.source.grant(tuple(rule for rule in source.rules if rule.action != "test_connection"))
    with pytest.raises(AccessDeniedError):
        probe.confirm(registry, command(after), actor, uuid4())
    assert case.transport.sent == 0
    source.source.grant(source.rules)
    accepted = probe.confirm(registry, command(after), actor, uuid4())
    probe.thread.join(10)
    assert not probe.thread.is_alive()
    result = case.service.get_test(registry, accepted.id, actor, uuid4())
    assert result.status == "passed" and result.credential_generation == after.credential_generation
    assert case.transport.sent == 1
    probe.close()
