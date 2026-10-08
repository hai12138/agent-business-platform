"""Real PG security ordering and forged source negatives; no engine/channel calls."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_model_governance_http import restart_app as restart_app
from test_plugin_http import Scenario, create, payload
from test_plugin_http import origin as origin
from test_plugin_http import scenario as scenario

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.plugins.domain import CreateManifest, ManifestReceipt, ManifestRecord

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


def test_revoke_waits_for_authorized_command_then_denies_replay_and_receipt(
    scenario: Scenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered, release = threading.Event(), threading.Event()
    require = scenario.service.require

    def held_require(
        subject: Subject, action: str, current: ManifestRecord | None, trace: UUID
    ) -> None:
        require(subject, action, current, trace)
        entered.set()
        assert release.wait(5)

    monkeypatch.setattr(scenario.service, "require", held_require)
    body = CreateManifest.model_validate(payload())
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
        scenario.service.receipt(
            receipt.manifest_id, "create", body.idempotency_key, actor, uuid4()
        )
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute("SELECT count(*) FROM platform_plugins.manifest").fetchone() == (
            1,
        )
        assert connection.execute("SELECT count(*) FROM platform_plugins.outbox").fetchone() == (1,)


def test_command_waits_for_revoke_then_creates_no_journal(scenario: Scenario) -> None:
    actor = Subject(scenario.secured.reader_id, SubjectKind.HUMAN)
    body = CreateManifest.model_validate(payload())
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
        for table in ("manifest", "manifest_revision", "manifest_receipt", "outbox"):
            assert connection.execute(
                "SELECT count(*) FROM platform_plugins." + table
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
    identity, event_id = UUID(first["manifest_id"]), uuid4()
    with (
        pytest.raises(psycopg.errors.CheckViolation) as rejected,
        psycopg.connect(scenario.dsn) as connection,
    ):
        connection.execute(
            "UPDATE platform_plugins.manifest SET revision=2 WHERE id=%s", (identity,)
        )
        connection.execute(
            "INSERT INTO platform_plugins.manifest_revision "
            "SELECT manifest_id,2,configuration,canonical,configuration_digest,"
            "actor_id,trace_id,reason,created_at FROM platform_plugins.manifest_revision "
            "WHERE manifest_id=%s AND revision=1",
            (identity,),
        )
        actor = scenario.secured.admin_id if forgery == "actor" else scenario.secured.reader_id
        trace = uuid4() if forgery == "trace" else None
        operation = "create" if forgery == "operation" else "update"
        parent = UUID(second["manifest_id"]) if forgery == "parent" else identity
        connection.execute(
            "INSERT INTO platform_plugins.outbox "
            "(id,manifest_id,revision,operation,actor_id,trace_id,occurred_at,payload) "
            "SELECT %s,%s,2,%s,%s,COALESCE(%s,trace_id),"
            "created_at + CASE WHEN %s THEN interval '1 second' ELSE interval '0' END,"
            "CASE WHEN %s THEN '{}'::jsonb ELSE jsonb_build_object("
            "'schema','generic-plugin-runtime.v1','id',%s::uuid,'aggregate_id',%s::uuid,"
            "'revision',2,'operation',%s::text,'actor_id',%s::uuid,"
            "'trace_id',COALESCE(%s::uuid,trace_id)) END "
            "FROM platform_plugins.manifest_revision WHERE manifest_id=%s AND revision=2",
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
        assert error.diag.message_primary == "plugin event source conflict"
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT revision FROM platform_plugins.manifest WHERE id=%s", (identity,)
        ).fetchone() == (1,)
        assert connection.execute("SELECT count(*) FROM platform_plugins.outbox").fetchone() == (2,)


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
                "INSERT INTO platform_plugins.manifest_version "
                "SELECT manifest_id,revision,id,occurred_at FROM platform_plugins.outbox "
                "WHERE id=%s",
                (first["event_id"],),
            )
        else:
            actor = scenario.secured.admin_id if forgery == "actor" else scenario.secured.reader_id
            parent = second["manifest_id"] if forgery == "parent" else first["manifest_id"]
            operation = "update" if forgery == "operation" else "create"
            key = uuid4()
            connection.execute(
                "INSERT INTO platform_plugins.manifest_receipt "
                "(actor_id,operation,idempotency_key,manifest_id,accepted_revision,"
                "request_digest,event_id,version,payload) VALUES "
                "(%s,%s,%s,%s,1,repeat('0',64),%s,NULL,jsonb_build_object("
                "'manifest_id',%s::uuid,'operation',%s::text,'idempotency_key',%s::uuid,"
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
        "plugin version source conflict"
        if forgery == "version"
        else "plugin receipt source conflict"
    )
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_plugins.manifest_receipt"
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM platform_plugins.manifest_version"
        ).fetchone() == (0,)


@pytest.mark.parametrize("operation", ["update", "publish"])
def test_complete_matching_sources_commit_without_guard_false_positive(
    scenario: Scenario, origin: str, operation: str
) -> None:
    first = create(origin)
    identity, event_id, key = UUID(first["manifest_id"]), uuid4(), uuid4()
    receipt = ManifestReceipt(
        manifest_id=identity,
        operation="publish" if operation == "publish" else "update",
        idempotency_key=key,
        accepted_revision=2,
        event_id=event_id,
        version=2 if operation == "publish" else None,
    )
    with psycopg.connect(scenario.dsn) as connection:
        connection.execute(
            "UPDATE platform_plugins.manifest SET revision=2 WHERE id=%s", (identity,)
        )
        connection.execute(
            "INSERT INTO platform_plugins.manifest_revision "
            "SELECT manifest_id,2,configuration,canonical,configuration_digest,"
            "actor_id,trace_id,reason,created_at FROM platform_plugins.manifest_revision "
            "WHERE manifest_id=%s AND revision=1",
            (identity,),
        )
        connection.execute(
            "INSERT INTO platform_plugins.outbox "
            "(id,manifest_id,revision,operation,actor_id,trace_id,occurred_at,payload) "
            "SELECT %s,manifest_id,revision,%s,actor_id,trace_id,created_at,"
            "jsonb_build_object('schema','generic-plugin-runtime.v1','id',%s::uuid,"
            "'aggregate_id',manifest_id,'revision',revision,'operation',%s::text,"
            "'actor_id',actor_id,'trace_id',trace_id) "
            "FROM platform_plugins.manifest_revision WHERE manifest_id=%s AND revision=2",
            (event_id, operation, event_id, operation, identity),
        )
        if operation == "publish":
            connection.execute(
                "INSERT INTO platform_plugins.manifest_version "
                "SELECT manifest_id,revision,id,occurred_at FROM platform_plugins.outbox "
                "WHERE id=%s",
                (event_id,),
            )
        connection.execute(
            "INSERT INTO platform_plugins.manifest_receipt "
            "(actor_id,operation,idempotency_key,manifest_id,accepted_revision,request_digest,"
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
    with psycopg.connect(scenario.dsn) as connection:
        assert connection.execute(
            "SELECT revision FROM platform_plugins.manifest WHERE id=%s", (identity,)
        ).fetchone() == (2,)
        assert connection.execute("SELECT count(*) FROM platform_plugins.outbox").fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM platform_plugins.manifest_receipt"
        ).fetchone() == (2,)
        assert connection.execute(
            "SELECT count(*) FROM platform_plugins.manifest_version"
        ).fetchone() == (int(operation == "publish"),)
