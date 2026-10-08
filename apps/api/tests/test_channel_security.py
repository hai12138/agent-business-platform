"""Real PG security ordering and forged source negatives; no engine/channel calls."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_channel_http import Scenario, create, payload
from test_channel_http import origin as origin
from test_channel_http import scenario as scenario
from test_model_governance_http import restart_app as restart_app

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.notification_channels.domain import (
    ChannelError,
    ChannelReceipt,
    ChannelRecord,
    CreateChannel,
    DisableChannel,
    PublishChannel,
)
from agent_platform_api.persistence.connection import platform_connection

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def wait_for_security_lock(dsn: str, before: set[int]) -> None:
    """Prove a second backend is waiting for the security row, not just a slow thread."""
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with psycopg.connect(dsn, autocommit=True) as connection:
            rows = connection.execute(
                "SELECT pid FROM pg_stat_activity WHERE datname=current_database() "
                "AND wait_event_type='Lock' AND query LIKE "
                "'SELECT singleton FROM platform_access.state FOR UPDATE%'"
            ).fetchall()
        if any(row[0] not in before for row in rows):
            return
        time.sleep(0.01)
    pytest.fail("competing backend did not wait on the security latch")


def backend_ids(dsn: str) -> set[int]:
    with psycopg.connect(dsn, autocommit=True) as connection:
        return {row[0] for row in connection.execute("SELECT pid FROM pg_stat_activity")}


def test_disable_commits_before_waiting_publication(scenario: Scenario, origin: str) -> None:
    first = create(origin)
    identity = UUID(first["channel_id"])
    actor = Subject(scenario.secured.reader_id, SubjectKind.HUMAN)
    before = backend_ids(scenario.dsn)
    with ThreadPoolExecutor(max_workers=1) as executor:
        with platform_connection(scenario.dsn):
            scenario.service.command(
                "disable",
                DisableChannel(
                    expected_revision=1,
                    reason="Disable before publication",
                    disabled=True,
                    idempotency_key=uuid4(),
                ),
                actor,
                uuid4(),
                identity,
            )
            pending = executor.submit(
                scenario.service.command,
                "publish",
                PublishChannel(
                    expected_revision=1,
                    reason="Competing publication",
                    idempotency_key=uuid4(),
                ),
                actor,
                uuid4(),
                identity,
            )
            wait_for_security_lock(scenario.dsn, before)
            assert not pending.done()
        with pytest.raises(ChannelError, match="channel_disabled"):
            pending.result(5)
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_channel.channel_version"
        ).fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM platform_channel.outbox").fetchone() == (2,)


def test_publication_then_waiting_disable_preserves_exact_history(
    scenario: Scenario, origin: str
) -> None:
    first = create(origin)
    identity = UUID(first["channel_id"])
    actor = Subject(scenario.secured.reader_id, SubjectKind.HUMAN)
    before = backend_ids(scenario.dsn)
    with ThreadPoolExecutor(max_workers=1) as executor:
        with platform_connection(scenario.dsn):
            scenario.service.command(
                "publish",
                PublishChannel(
                    expected_revision=1,
                    reason="Publish before disable",
                    idempotency_key=uuid4(),
                ),
                actor,
                uuid4(),
                identity,
            )
            pending = executor.submit(
                scenario.service.command,
                "disable",
                DisableChannel(
                    expected_revision=2,
                    reason="Disable current publication",
                    disabled=True,
                    idempotency_key=uuid4(),
                ),
                actor,
                uuid4(),
                identity,
            )
            wait_for_security_lock(scenario.dsn, before)
            assert not pending.done()
        assert pending.result(5).accepted_revision == 3
    published = scenario.service.published(identity, 2, actor, uuid4())
    assert published.disabled and published.version == 2
    assert published.configuration.model_dump(mode="json") == payload()["configuration"]


@pytest.mark.parametrize("operation", ["publish", "disable"])
def test_sql_publication_and_disable_cannot_change_configuration(
    scenario: Scenario, origin: str, operation: str
) -> None:
    from agent_platform_api.notification_channels.domain import canonical

    first = create(origin)
    text = canonical({**payload()["configuration"], "name": "Forged replacement"})
    event_id = uuid4()
    with (
        pytest.raises(psycopg.errors.CheckViolation) as rejected,
        psycopg.connect(scenario.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_channel.channel SET revision=2,disabled=%s WHERE id=%s",
            (operation == "disable", first["channel_id"]),
        )
        connection.execute(
            "INSERT INTO platform_channel.channel_revision SELECT channel_id,2,%s::jsonb,%s,"
            "encode(sha256(convert_to(%s,'UTF8')),'hex'),actor_id,trace_id,reason,created_at "
            "FROM platform_channel.channel_revision WHERE channel_id=%s AND revision=1",
            (text, text, text, first["channel_id"]),
        )
        connection.execute(
            "INSERT INTO platform_channel.outbox "
            "(id,channel_id,revision,operation,actor_id,trace_id,occurred_at,payload) "
            "SELECT %s,channel_id,2,%s,actor_id,trace_id,created_at,"
            "jsonb_build_object('schema','notification-channel.v1','id',%s::uuid,"
            "'aggregate_id',channel_id,'revision',2,'operation',%s::text,"
            "'actor_id',actor_id,'trace_id',trace_id) "
            "FROM platform_channel.channel_revision WHERE channel_id=%s AND revision=2",
            (event_id, operation, event_id, operation, first["channel_id"]),
        )
        pytest.fail("publication/disable mutated its configuration")
    assert (
        rejected.value.diag.message_primary == "channel publication/disable changed configuration"
    )
    assert scenario.service.repository.get(UUID(first["channel_id"])).revision == 1


@pytest.mark.parametrize("change", ["owner", "mode", "environment"])
def test_sql_immutable_parent_rejects_direct_rewrite(
    scenario: Scenario, origin: str, change: str
) -> None:
    first = create(origin)
    assignment = {
        "owner": "owner_id='" + str(scenario.secured.admin_id) + "'",
        "mode": "mode='webhook'",
        "environment": "environment='PROD'",
    }[change]
    with (
        pytest.raises(psycopg.errors.CheckViolation) as rejected,
        psycopg.connect(scenario.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_channel.channel SET revision=2," + assignment + " WHERE id=%s",
            (first["channel_id"],),
        )
        pytest.fail("parent rewrite passed its immediate guard")
    assert rejected.value.diag.message_primary == "channel transition conflict"


@pytest.mark.parametrize("change", [{"address": "synthetic@example.test"}, {"name": None}])
def test_sql_configuration_cannot_add_external_fields_or_null_name(
    scenario: Scenario, origin: str, change: dict[str, object]
) -> None:
    from agent_platform_api.notification_channels.domain import canonical

    first = create(origin)
    value = {**payload()["configuration"], **change}
    text = canonical(value)
    with (
        pytest.raises(psycopg.errors.CheckViolation) as rejected,
        psycopg.connect(scenario.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_channel.channel SET revision=2 WHERE id=%s", (first["channel_id"],)
        )
        connection.execute(
            "INSERT INTO platform_channel.channel_revision SELECT channel_id,2,%s,%s,"
            "encode(sha256(convert_to(%s,'UTF8')),'hex'),actor_id,trace_id,reason,created_at "
            "FROM platform_channel.channel_revision WHERE channel_id=%s AND revision=1",
            (Jsonb(value), text, text, first["channel_id"]),
        )
        pytest.fail("invalid configuration passed its immediate check")
    assert rejected.value.diag.table_name == "channel_revision"


def test_revoke_waits_for_authorized_command_then_denies_replay_and_receipt(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, release = threading.Event(), threading.Event()
    require = scenario.service.require

    def held_require(
        subject: Subject, action: str, current: ChannelRecord | None, trace: UUID
    ) -> None:
        require(subject, action, current, trace)
        entered.set()
        assert release.wait(5)

    monkeypatch.setattr(scenario.service, "require", held_require)
    body = CreateChannel.model_validate(payload())
    actor = Subject(scenario.secured.reader_id, SubjectKind.HUMAN)
    before = backend_ids(scenario.dsn)
    with ThreadPoolExecutor(max_workers=2) as executor:
        accepted = executor.submit(scenario.service.command, "create", body, actor, uuid4())
        try:
            assert entered.wait(5)
            revoked = executor.submit(scenario.grant, ())
            wait_for_security_lock(scenario.dsn, before)
            assert not revoked.done()
        finally:
            release.set()
        receipt = accepted.result(5)
        revoked.result(5)
    with pytest.raises(AccessDeniedError):
        scenario.service.command("create", body, actor, uuid4())
    with pytest.raises(AccessDeniedError):
        scenario.service.receipt(receipt.channel_id, "create", body.idempotency_key, actor, uuid4())
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute("SELECT count(*) FROM platform_channel.channel").fetchone() == (
            1,
        )
        assert connection.execute("SELECT count(*) FROM platform_channel.outbox").fetchone() == (1,)


def test_command_waits_for_revoke_then_creates_no_journal(scenario: Scenario) -> None:
    actor = Subject(scenario.secured.reader_id, SubjectKind.HUMAN)
    body = CreateChannel.model_validate(payload())
    before = backend_ids(scenario.dsn)
    with ThreadPoolExecutor(max_workers=1) as executor:
        with platform_connection(scenario.dsn):
            scenario.grant(())
            denied = executor.submit(scenario.service.command, "create", body, actor, uuid4())
            wait_for_security_lock(scenario.dsn, before)
            assert not denied.done()
        with pytest.raises(AccessDeniedError):
            denied.result(5)
    with psycopg.connect(scenario.dsn) as connection:
        for table in ("channel", "channel_revision", "channel_receipt", "outbox"):
            assert connection.execute(
                "SELECT count(*) FROM platform_channel." + table
            ).fetchone() == (0,)


@pytest.mark.parametrize(
    "forgery",
    ["actor", "trace", "time", "operation", "payload", "parent"],
)
def test_event_source_forgery_rolls_back_complete_revision(
    scenario: Scenario, origin: str, forgery: str
) -> None:
    first = create(origin)
    second = create(origin)
    identity, event_id = UUID(first["channel_id"]), uuid4()
    with (
        pytest.raises(psycopg.errors.CheckViolation) as rejected,
        psycopg.connect(scenario.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_channel.channel SET revision=2 WHERE id=%s", (identity,)
        )
        connection.execute(
            "INSERT INTO platform_channel.channel_revision "
            "SELECT channel_id,2,configuration,canonical,configuration_digest,"
            "actor_id,trace_id,reason,created_at FROM platform_channel.channel_revision "
            "WHERE channel_id=%s AND revision=1",
            (identity,),
        )
        actor = scenario.secured.admin_id if forgery == "actor" else scenario.secured.reader_id
        trace = uuid4() if forgery == "trace" else None
        operation = "create" if forgery == "operation" else "update"
        parent = UUID(second["channel_id"]) if forgery == "parent" else identity
        connection.execute(
            "INSERT INTO platform_channel.outbox "
            "(id,channel_id,revision,operation,actor_id,trace_id,occurred_at,payload) "
            "SELECT %s,%s,2,%s,%s,COALESCE(%s,trace_id),"
            "created_at + CASE WHEN %s THEN interval '1 second' ELSE interval '0' END,"
            "CASE WHEN %s THEN '{}'::jsonb ELSE jsonb_build_object("
            "'schema','notification-channel.v1','id',%s::uuid,'aggregate_id',%s::uuid,"
            "'revision',2,'operation',%s::text,'actor_id',%s::uuid,"
            "'trace_id',COALESCE(%s::uuid,trace_id)) END "
            "FROM platform_channel.channel_revision WHERE channel_id=%s AND revision=2",
            (
                event_id,
                parent,
                operation,
                actor,
                trace,
                forgery == "time",
                forgery == "payload",
                event_id,
                parent,
                operation,
                actor,
                trace,
                identity,
            ),
        )
        pytest.fail("forged event was accepted before deferred atomic checks")
    error = rejected.value
    assert error.sqlstate == "23514"
    if forgery == "payload":
        assert error.diag.table_name == "outbox" and error.diag.constraint_name
        assert "violates check constraint" in str(error)
    else:
        assert error.diag.message_primary == "channel event source conflict"
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT revision FROM platform_channel.channel WHERE id=%s", (identity,)
        ).fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM platform_channel.outbox").fetchone() == (2,)


@pytest.mark.parametrize("forgery", ["actor", "parent", "operation", "version"])
def test_receipt_and_publication_source_forgery_is_rejected(
    scenario: Scenario, origin: str, forgery: str
) -> None:
    first, second = create(origin), create(origin)
    with (
        pytest.raises(psycopg.errors.CheckViolation) as rejected,
        psycopg.connect(scenario.dsn) as connection,
    ):
        if forgery == "version":
            connection.execute(
                "INSERT INTO platform_channel.channel_version "
                "SELECT channel_id,revision,id,occurred_at FROM platform_channel.outbox "
                "WHERE id=%s",
                (first["event_id"],),
            )
        else:
            actor = scenario.secured.admin_id if forgery == "actor" else scenario.secured.reader_id
            parent = second["channel_id"] if forgery == "parent" else first["channel_id"]
            operation = "update" if forgery == "operation" else "create"
            key = uuid4()
            connection.execute(
                "INSERT INTO platform_channel.channel_receipt "
                "(actor_id,operation,idempotency_key,channel_id,accepted_revision,"
                "request_digest,event_id,version,payload) VALUES "
                "(%s,%s,%s,%s,1,repeat('0',64),%s,NULL,jsonb_build_object("
                "'channel_id',%s::uuid,'operation',%s::text,'idempotency_key',%s::uuid,"
                "'accepted_revision',1,'event_id',%s::uuid,'version',NULL))",
                (
                    actor,
                    operation,
                    key,
                    parent,
                    first["event_id"],
                    parent,
                    operation,
                    key,
                    first["event_id"],
                ),
            )
        pytest.fail("forged source was accepted before deferred atomic checks")
    assert rejected.value.sqlstate == "23514"
    assert rejected.value.diag.message_primary == (
        "channel version source conflict"
        if forgery == "version"
        else "channel receipt source conflict"
    )
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_channel.channel_receipt"
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM platform_channel.channel_version"
        ).fetchone() == (0,)


@pytest.mark.parametrize(
    ("operation", "omitted"),
    [("update", None), ("publish", None), ("publish", "receipt"), ("publish", "version")],
)
def test_complete_sources_commit_and_missing_publication_parts_roll_back(
    scenario: Scenario, origin: str, operation: str, omitted: str | None
) -> None:
    first = create(origin)
    identity, event_id, key = UUID(first["channel_id"]), uuid4(), uuid4()
    receipt = ChannelReceipt(
        channel_id=identity,
        operation="publish" if operation == "publish" else "update",
        idempotency_key=key,
        accepted_revision=2,
        event_id=event_id,
        version=2 if operation == "publish" else None,
    )
    expected = pytest.raises(psycopg.errors.CheckViolation) if omitted else nullcontext()
    with expected as rejected:
        with psycopg.connect(scenario.dsn) as connection:
            connection.execute(
                "UPDATE platform_channel.channel SET revision=2 WHERE id=%s", (identity,)
            )
            connection.execute(
                "INSERT INTO platform_channel.channel_revision "
                "SELECT channel_id,2,configuration,canonical,configuration_digest,"
                "actor_id,trace_id,reason,created_at FROM platform_channel.channel_revision "
                "WHERE channel_id=%s AND revision=1",
                (identity,),
            )
            connection.execute(
                "INSERT INTO platform_channel.outbox "
                "(id,channel_id,revision,operation,actor_id,trace_id,occurred_at,payload) "
                "SELECT %s,channel_id,revision,%s,actor_id,trace_id,created_at,"
                "jsonb_build_object('schema','notification-channel.v1','id',%s::uuid,"
                "'aggregate_id',channel_id,'revision',revision,'operation',%s::text,"
                "'actor_id',actor_id,'trace_id',trace_id) "
                "FROM platform_channel.channel_revision WHERE channel_id=%s AND revision=2",
                (event_id, operation, event_id, operation, identity),
            )
            if operation == "publish" and omitted != "version":
                connection.execute(
                    "INSERT INTO platform_channel.channel_version "
                    "SELECT channel_id,revision,id,occurred_at FROM platform_channel.outbox "
                    "WHERE id=%s",
                    (event_id,),
                )
            if omitted != "receipt":
                connection.execute(
                    "INSERT INTO platform_channel.channel_receipt "
                    "(actor_id,operation,idempotency_key,channel_id,accepted_revision,request_digest,"
                    "event_id,version,payload) VALUES (%s,%s,%s,%s,2,repeat('0',64),%s,%s,%s)",
                    (
                        scenario.secured.reader_id,
                        operation,
                        key,
                        identity,
                        event_id,
                        receipt.version,
                        Jsonb(receipt.model_dump(mode="json")),
                    ),
                )
    if omitted:
        assert rejected is not None
        assert rejected.value.sqlstate == "23514"
        assert (
            rejected.value.diag.message_primary == "channel atomic event/receipt/version required"
        )
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT revision FROM platform_channel.channel WHERE id=%s", (identity,)
        ).fetchone() == (1 if omitted else 2,)
        assert connection.execute("SELECT count(*) FROM platform_channel.outbox").fetchone() == (
            1 if omitted else 2,
        )
        assert connection.execute(
            "SELECT count(*) FROM platform_channel.channel_receipt"
        ).fetchone() == (1 if omitted else 2,)
        assert connection.execute(
            "SELECT count(*) FROM platform_channel.channel_version"
        ).fetchone() == (int(operation == "publish" and omitted is None),)
