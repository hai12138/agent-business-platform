"""Real disposable PostgreSQL/TCP HTTP; synthetic external IdP, no runtime executor."""

import json
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
import uvicorn
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_channel_domain import configuration
from test_model_governance_http import request
from test_model_governance_http import restart_app as restart_app
from tools.business_policy_owned_workflow import _localhost_endpoint

from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.events.delivery import EventDispatcher, EventEnvelope
from agent_platform_api.notification_channels.domain import CreateChannel
from agent_platform_api.notification_channels.service import ChannelService
from agent_platform_api.persistence.channel_migrations import ChannelMigrationRunner
from agent_platform_api.persistence.channel_repository import PostgresChannelRepository
from agent_platform_api.persistence.delivery_migrations import DeliveryMigrationRunner
from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
from agent_platform_api.persistence.journal_migrations import JournalMigrationRunner
from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass
class Scenario:
    dsn: str
    secured: SecuredHttp
    service: ChannelService
    role: UUID
    rules: tuple[PermissionPolicy, ...]

    def grant(self, rules: tuple[PermissionPolicy, ...]) -> None:
        self.secured.store.replace_role_policies(
            PermissionDomain.PLATFORM,
            self.role,
            tuple(replace(rule, id=uuid4()) for rule in rules),
            expected_version=self.secured.store.policy_snapshot().version,
            actor_id=self.secured.admin_id,
        )


@pytest.fixture
def scenario(database: str, secured: SecuredHttp) -> Iterator[Scenario]:
    runner = ChannelMigrationRunner(database)
    runner.up()
    service = ChannelService(PostgresChannelRepository(database), secured.access)
    secured.app.state.channel_service = service
    role = secured.roles.create_role(code="channel-manager", name="Explicit channel manager")
    secured.roles.assign_user(role.id, secured.reader_id)
    rules = tuple(
        PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            action,
            "notification_channel",
            DecisionEffect.ALLOW,
            environment="TEST",
        )
        for action in ("read", "create", "update", "publish", "disable")
    )
    value = Scenario(database, secured, service, role.id, rules)
    value.grant(rules)
    try:
        yield value
    finally:
        runner.down()


@pytest.fixture
def origin(scenario: Scenario) -> Iterator[str]:
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(64)
    server = uvicorn.Server(uvicorn.Config(scenario.secured.app, log_level="critical"))
    thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
    thread.start()
    deadline = time.monotonic() + 5
    while not server.started and time.monotonic() < deadline:
        time.sleep(0.01)
    assert server.started
    try:
        yield f"http://127.0.0.1:{listener.getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(5)
        listener.close()
        assert not thread.is_alive()


def payload() -> dict[str, Any]:
    return {
        "configuration": configuration().model_dump(mode="json"),
        "reason": "Governed synthetic configuration",
        "idempotency_key": str(uuid4()),
    }


def create(origin: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
    status, value = request(origin, "notification-channels", "POST", body or payload())
    assert status == 201, value
    return dict(value)


def command(expected: int) -> dict[str, Any]:
    return {
        "expected_revision": expected,
        "reason": "Explicit synthetic command",
        "idempotency_key": str(uuid4()),
    }


def test_exact_publication_history_cas_disable_and_receipt_recovery(
    scenario: Scenario, origin: str
) -> None:
    body = payload()
    first = create(origin, body)
    path = "notification-channels/" + first["channel_id"]
    original = request(origin, path)[1]
    # Lost response: discover the durable receipt, then replay without another write.
    receipt_path = path + "/receipts/create/" + body["idempotency_key"]
    assert request(origin, receipt_path)[1] == first
    assert create(origin, body) == first
    status, published = request(origin, path + "/versions", "POST", command(1))
    assert status == 200 and published["version"] == 2
    version_path = path + "/versions/2"
    version = request(origin, version_path)[1]
    assert version["configuration"] == original["configuration"]
    assert version["external_delivery_enabled"] is False and version["schema_validated"] is True
    changed = {**command(2), "configuration": {**body["configuration"], "name": "New draft"}}
    assert request(origin, path + "/revisions", "POST", changed)[0] == 200
    assert request(origin, path + "/revisions", "POST", changed)[0] == 200
    assert (
        request(origin, path + "/revisions", "POST", {**changed, "idempotency_key": str(uuid4())})[
            0
        ]
        == 409
    )
    assert request(origin, version_path)[1] == version
    assert (
        request(origin, path + "/revisions/1")[1]["configuration_digest"]
        == original["configuration_digest"]
    )
    assert request(origin, path + "/revisions?limit=2")[1]["next_offset"] == 2
    assert (
        request(origin, path + "/availability", "POST", {**command(3), "disabled": True})[0] == 200
    )
    disabled = request(origin, version_path)[1]
    assert disabled == {**version, "disabled": True}
    assert request(origin, path + "/versions", "POST", command(4))[0] == 409
    assert (
        request(origin, path + "/availability", "POST", {**command(4), "disabled": False})[0] == 422
    )
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute("SELECT count(*) FROM platform_channel.outbox").fetchone() == (4,)
        assert connection.execute(
            "SELECT count(*) FROM platform_channel.channel_receipt"
        ).fetchone() == (4,)
        assert connection.execute(
            "SELECT count(*) FROM platform_channel.channel_version"
        ).fetchone() == (1,)


def test_independent_permissions_current_revoke_service_and_environment_denial(
    scenario: Scenario, origin: str
) -> None:
    body = payload()
    assert request(origin, "notification-channels", "POST", body, "admin-token")[0] == 403
    assert (
        request(
            origin,
            "notification-channels",
            "POST",
            {**body, "configuration": {**body["configuration"], "environment": "PROD"}},
        )[0]
        == 422
    )
    first = create(origin, body)
    path = "notification-channels/" + first["channel_id"]
    with pytest.raises(AccessDeniedError):
        scenario.service.command(
            "create",
            CreateChannel.model_validate(body),
            Subject(scenario.secured.reader_id, SubjectKind.SERVICE),
            uuid4(),
        )
    scenario.grant(tuple(rule for rule in scenario.rules if rule.action == "read"))
    assert request(origin, path)[0] == 200
    assert request(origin, path + "/versions", "POST", command(1))[0] == 403
    assert request(origin, "notification-channels", "POST", body)[0] == 403
    assert request(origin, path + "/receipts/create/" + body["idempotency_key"])[0] == 403
    scenario.grant(())
    assert request(origin, path)[0] == 403
    assert request(origin, "notification-channels")[0] == 403
    scenario.grant(tuple(replace(rule, environment="PROD") for rule in scenario.rules))
    assert request(origin, path)[0] == 403


def test_resource_scope_actor_receipts_and_key_retarget(scenario: Scenario, origin: str) -> None:
    first, second = create(origin), create(origin)
    path, other = (
        "notification-channels/" + first["channel_id"],
        "notification-channels/" + second["channel_id"],
    )
    body = command(1)
    assert request(origin, path + "/versions", "POST", body)[0] == 200
    assert request(origin, other + "/versions", "POST", body)[0] == 409
    assert (
        request(origin, path + "/versions", "POST", {**body, "reason": "Different request"})[0]
        == 409
    )
    receipt_path = path + "/receipts/publish/" + body["idempotency_key"]
    # A separate authorized Human still cannot retrieve another actor's receipt.
    scenario.secured.roles.assign_user(scenario.role, scenario.secured.admin_id)
    assert request(origin, receipt_path, token="admin-token")[0] == 404
    scenario.grant(
        tuple(
            replace(
                rule, scope=DataScope.EXPLICIT_RESOURCES, resource_ids=(UUID(first["channel_id"]),)
            )
            for rule in scenario.rules
        )
    )
    assert request(origin, path)[0] == 200
    assert request(origin, other)[0] == 403
    assert request(origin, "notification-channels")[0] == 403
    assert request(origin, other + "/receipts/create/" + second["idempotency_key"])[0] == 403


@pytest.mark.parametrize("query", ["owner=any", "limit=1&limit=2", "offset=10001", "limit=0"])
def test_closed_query(origin: str, query: str) -> None:
    assert request(origin, "notification-channels?" + query)[0] == 422


@pytest.mark.parametrize("field", ["script", "actor_id", "execution_state", "verified"])
def test_closed_body_rejects_forged_authority_without_reflection(origin: str, field: str) -> None:
    body = payload()
    body["configuration"][field] = "synthetic-private-rejected-value"
    status, result = request(origin, "notification-channels", "POST", body)
    assert status == 422 and "synthetic-private-rejected-value" not in json.dumps(result)


@pytest.mark.parametrize("scope", [DataScope.SELF_OWNED, DataScope.EXPLICIT_RESOURCES])
def test_noncollection_scopes_cannot_create_or_enumerate(
    scenario: Scenario, origin: str, scope: DataScope
) -> None:
    first = create(origin)
    scenario.grant(
        tuple(
            replace(
                rule,
                scope=scope,
                resource_ids=(UUID(first["channel_id"]),)
                if scope == DataScope.EXPLICIT_RESOURCES
                else (),
            )
            for rule in scenario.rules
        )
    )
    assert request(origin, "notification-channels/" + first["channel_id"])[0] == 200
    assert request(origin, "notification-channels")[0] == 403
    assert request(origin, "notification-channels", "POST", payload())[0] == 403


def test_canonical_revision_and_unknown_receipt(origin: str) -> None:
    first = create(origin)
    path = "notification-channels/" + first["channel_id"]
    for value in ("01", "0", "-1", "+1", "10000000000", "latest"):
        assert request(origin, path + "/revisions/" + value)[0] == 422
    assert request(origin, path + "/receipts/create/" + str(uuid4()))[0] == 404


def test_stable_owner_self_scope_after_other_human_revision(
    scenario: Scenario, origin: str
) -> None:
    first = create(origin)
    path = "notification-channels/" + first["channel_id"]
    scenario.secured.roles.assign_user(scenario.role, scenario.secured.admin_id)
    assert (
        request(
            origin,
            path + "/revisions",
            "POST",
            {
                **command(1),
                "configuration": configuration().model_dump(mode="json"),
            },
            "admin-token",
        )[0]
        == 200
    )
    row = request(origin, path)[1]
    assert row["owner_id"] == str(scenario.secured.reader_id)
    assert row["actor_id"] == str(scenario.secured.admin_id)
    scenario.grant(
        tuple(
            replace(rule, scope=DataScope.SELF_OWNED)
            for rule in scenario.rules
            if rule.action == "read"
        )
    )
    assert request(origin, path)[0] == 200
    assert request(origin, path, token="admin-token")[0] == 403


def test_no_runtime_or_notification_admission_composed(scenario: Scenario, origin: str) -> None:
    first = create(origin)
    assert (
        request(origin, "notification-channels/" + first["channel_id"] + "/execute", "POST", {})[0]
        == 403
    )
    paths = scenario.secured.app.openapi()["paths"]
    assert not any("plugin-runtime" in path or "notification-intents" in path for path in paths)
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT to_regclass('platform_channel.notification_intent')"
        ).fetchone() == (None,)


def test_concurrent_duplicate_and_competing_cas(scenario: Scenario, origin: str) -> None:
    body = payload()
    with ThreadPoolExecutor(max_workers=4) as executor:
        results = list(executor.map(lambda _: create(origin, body), range(4)))
    assert all(result == results[0] for result in results)
    path = "notification-channels/" + results[0]["channel_id"] + "/revisions"
    with ThreadPoolExecutor(max_workers=2) as executor:
        statuses = list(
            executor.map(
                lambda name: request(
                    origin,
                    path,
                    "POST",
                    {
                        **command(1),
                        "configuration": {**body["configuration"], "name": name},
                    },
                )[0],
                ("Draft A", "Draft B"),
            )
        )
    assert sorted(statuses) == [200, 409]
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute("SELECT count(*) FROM platform_channel.channel").fetchone() == (
            1,
        )
        assert connection.execute("SELECT count(*) FROM platform_channel.outbox").fetchone() == (2,)


def test_sql_atomicity_hash_immutability_and_unknown_dependency_rollback(
    scenario: Scenario, origin: str
) -> None:
    first = create(origin)
    path = "notification-channels/" + first["channel_id"]
    with pytest.raises(psycopg.errors.CheckViolation), psycopg.connect(scenario.dsn) as connection:
        connection.execute(
            "UPDATE platform_channel.channel SET revision=2 WHERE id=%s", (first["channel_id"],)
        )
        connection.execute(
            "INSERT INTO platform_channel.channel_revision SELECT channel_id,2,"
            "configuration,canonical,configuration_digest,actor_id,trace_id,reason,created_at "
            "FROM platform_channel.channel_revision WHERE revision=1"
        )
        # A matching new revision without receipt/Outbox must not commit.
    assert request(origin, path)[1]["revision"] == 1
    for statement in (
        "UPDATE platform_channel.channel_revision SET reason='tampered'",
        "DELETE FROM platform_channel.channel_receipt",
        "UPDATE platform_channel.outbox SET payload='{}'::jsonb",
        "TRUNCATE platform_channel.channel_version",
        "TRUNCATE platform_channel.channel CASCADE",
    ):
        with (
            pytest.raises(psycopg.errors.CheckViolation),
            psycopg.connect(scenario.dsn) as connection,
        ):
            connection.execute(statement)
    with pytest.raises(psycopg.errors.CheckViolation), psycopg.connect(scenario.dsn) as connection:
        connection.execute(
            "UPDATE platform_channel.channel SET revision=2 WHERE id=%s", (first["channel_id"],)
        )
        connection.execute(
            "INSERT INTO platform_channel.channel_revision SELECT channel_id,2,configuration,"
            "canonical,repeat('0',64),actor_id,trace_id,reason,created_at "
            "FROM platform_channel.channel_revision WHERE revision=1"
        )
    with psycopg.connect(scenario.dsn) as connection:
        connection.execute(
            "CREATE VIEW public.c5_owned_unknown_dependency "
            "AS SELECT id FROM platform_channel.channel"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            ChannelMigrationRunner(scenario.dsn).down()
        assert request(origin, path)[1]["revision"] == 1
        with psycopg.connect(scenario.dsn) as connection:
            assert connection.execute(
                "SELECT tablename FROM pg_tables WHERE schemaname='platform_channel' "
                "ORDER BY tablename"
            ).fetchall() == [
                ("channel",),
                ("channel_receipt",),
                ("channel_revision",),
                ("channel_version",),
                ("outbox",),
            ]
            assert connection.execute(
                "SELECT count(*) FROM pg_constraint WHERE "
                "conrelid='platform_channel.channel'::regclass AND contype='f' "
                "AND confrelid='platform_channel.channel_revision'::regclass"
            ).fetchone() == (1,)
            with pytest.raises(psycopg.errors.CheckViolation):
                connection.execute("UPDATE platform_channel.channel_revision SET reason='forged'")
    finally:
        with psycopg.connect(scenario.dsn) as connection:
            connection.execute("DROP VIEW public.c5_owned_unknown_dependency")


def test_explicit_outbox_delivery_retry_inbox_recovery_and_identity_only(
    scenario: Scenario, origin: str
) -> None:
    delivery, journal_runner = (
        DeliveryMigrationRunner(scenario.dsn),
        JournalMigrationRunner(scenario.dsn),
    )
    delivery.up()
    journal_runner.up()
    try:
        create(origin)
        journal = PostgresEventJournalRepository(scenario.dsn)

        class Consumer:
            name, version, fails = "controlled-channel-journal", 1, True

            def consume(self, event: EventEnvelope) -> None:
                assert event.stream == "notification_channels"
                assert set(event.payload) == {
                    "schema",
                    "id",
                    "aggregate_id",
                    "revision",
                    "operation",
                    "actor_id",
                    "trace_id",
                }
                journal.record(event)
                if self.fails:
                    raise RuntimeError("controlled local failure")

        consumer = Consumer()
        now = datetime.now(UTC)
        dispatcher = EventDispatcher(
            PostgresDeliveryRepository(scenario.dsn), (consumer,), clock=lambda: now
        )
        subscription = dispatcher.register(
            consumer=consumer.name,
            version=1,
            stream="notification_channels",
            actor_id=scenario.secured.reader_id,
            trace_id=uuid4(),
            max_attempts=1,
        )
        accepted = create(origin)
        assert dispatcher.scan(subscription.id) == 1
        now = datetime.now(UTC)
        result = dispatcher.dispatch_one(subscription.id)
        assert result is not None and result.state == "dead" and journal.events() == ()
        recovered = dispatcher.recover(
            subscription.id,
            result.id,
            expected_revision=result.revision,
            actor_id=scenario.secured.reader_id,
            trace_id=uuid4(),
        )
        consumer.fails = False
        now += timedelta(minutes=1)
        # Fresh dispatcher/repository: durable delivery survives service replacement.
        restarted = EventDispatcher(
            PostgresDeliveryRepository(scenario.dsn), (consumer,), clock=lambda: now
        )
        delivered = restarted.dispatch_one(subscription.id)
        assert (
            recovered.state == "pending"
            and delivered is not None
            and delivered.state == "delivered"
        )
        assert (
            restarted.scan(subscription.id) == 0 and restarted.dispatch_one(subscription.id) is None
        )
        assert len(journal.events()) == 1 and str(journal.events()[0].id) == accepted["event_id"]
    finally:
        journal_runner.down()
        delivery.down()


def test_real_api_process_restart_preserves_receipts_and_current_revoke(scenario: Scenario) -> None:
    probe = socket.socket()
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    address, retained, body = _localhost_endpoint(port), None, payload()
    for cycle in range(2):
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "test_channel_http:restart_app",
                "--factory",
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                "--log-level",
                "critical",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            ready = False
            for _ in range(100):
                assert process.poll() is None, "isolated API process exited"
                try:
                    ready = request(address, "notification-channels")[0] == 200
                except (OSError, json.JSONDecodeError):
                    pass
                if ready:
                    break
                time.sleep(0.05)
            assert ready
            if cycle == 0:
                retained = create(address, body)
            else:
                assert retained is not None and create(address, body) == retained
                scenario.grant(())
                assert request(address, "notification-channels", "POST", body)[0] == 403
        finally:
            process.terminate()
            process.wait(timeout=5)
