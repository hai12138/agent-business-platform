"""Owned S1 PostgreSQL only. Original content parents are real; live proofs/transport synthetic."""

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_admission_postgres import admission as admission
from test_content_configuration_postgres import configured as configured
from test_content_http import scenario as scenario
from test_content_live_rc2_postgres import LiveFixture
from test_content_live_rc2_postgres import live as live
from test_content_provider_broker import Fixture, build, material, provider_response

from agent_platform_api.content.domain import digest
from agent_platform_api.content.live_contracts import LiveCommandRecord, RetrieveLive
from agent_platform_api.content_provider.domain import (
    Admission,
    BrokerError,
    SourceFile,
    canonical,
)
from agent_platform_api.content_provider.repository import PostgresContentProviderLedger
from agent_platform_api.content_provider.service import ContentProviderBroker
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.content_live_command_repository import (
    PostgresLiveCommandRepository,
)

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]
PROPOSAL = Path(__file__).resolve().parents[3] / "migrations/proposals"


@pytest.fixture
def pg(live: LiveFixture) -> Iterator[Fixture]:
    dsn = live.base.base.scenario.dsn
    with psycopg.connect(dsn) as connection:
        connection.execute((PROPOSAL / "content_provider_broker_f.up.sql").read_text())
    try:
        live.claim()
        state = live.state()
        original = material("document_embedding")
        context = original.context.model_copy(
            update={
                "actor_id": live.actor.id,
                "asset_id": live.asset,
                "source_revision": live.generation.source_revision,
                "generation_id": live.generation.id,
                "source_digest": live.generation.source_digest,
                "configuration_digest": live.generation.configuration_digest,
                "target_id": state.intent_id,
                "state_revision": state.state_revision,
                "attempt_id": state.attempt_id,
                "fence": state.fence,
            }
        )
        policy = original.policy.model_copy(
            update={
                "owner_id": live.actor.id,
                "asset_id": live.asset,
                "generation_id": live.generation.id,
            }
        )
        assert state.lease_until is not None
        value = Admission.model_validate(
            {
                **original.model_dump(),
                "context": context,
                "policy": policy,
                "expires_at": min(policy.expires_at, state.lease_until),
                "sources": tuple(
                    SourceFile(id=s.file_id, sha256=s.sha256) for s in live.generation.sources
                ),
            }
        )
        yield build(value, PostgresContentProviderLedger(dsn))
    finally:
        # Only this positively validated disposable S1 fixture; never production rollback.
        with psycopg.connect(dsn) as connection:
            connection.execute("DROP SCHEMA platform_content_provider CASCADE")


def repository(f: Fixture) -> PostgresContentProviderLedger:
    assert isinstance(f.repository, PostgresContentProviderLedger)
    return f.repository


def test_real_parent_single_dispatch_replay_restart_and_readback(pg: Fixture) -> None:
    body = pg.execute()
    pg.service = ContentProviderBroker(
        PostgresContentProviderLedger(repository(pg).dsn),
        authority=pg.authority,
        credentials=pg.credentials,
        transport=pg.transport,
    )
    assert pg.execute() == body
    assert len(pg.service.completed(pg.admission.context, subject=pg.actor, trace_id=uuid4())) == 1
    assert pg.transport.calls == pg.credentials.calls == 1
    with psycopg.connect(repository(pg).dsn) as c:
        assert c.execute(
            "SELECT (SELECT count(*) FROM platform_content_provider.reservation),"
            "(SELECT count(*) FROM platform_content_provider.dispatch),"
            "(SELECT count(*) FROM platform_content_provider.completion)"
        ).fetchone() == (1, 1, 1)
        assert c.execute(
            "SELECT count(*) FROM platform_content.outbox WHERE "
            "payload->>'operation' LIKE 'content_provider.%'"
        ).fetchone() == (6,)


def test_owned_pg_concurrent_identical_request_has_one_effect(pg: Fixture) -> None:
    def call() -> bytes | str:
        try:
            return pg.execute()
        except BrokerError as error:
            assert error.code == "content_provider_unknown"
            return error.code

    with ThreadPoolExecutor(max_workers=5) as pool:
        results = list(pool.map(lambda _: call(), range(5)))
    assert any(isinstance(r, bytes) for r in results)
    assert pg.transport.calls == pg.credentials.calls == 1
    assert len(repository(pg).reservations(pg.admission.id)) == 1


def test_unknown_is_durable_and_is_not_resent_after_new_service(pg: Fixture) -> None:
    pg.transport.fail = True
    with pytest.raises(BrokerError, match="unknown"):
        pg.execute()
    pg.service = ContentProviderBroker(
        PostgresContentProviderLedger(repository(pg).dsn),
        authority=pg.authority,
        credentials=pg.credentials,
        transport=pg.transport,
    )
    with pytest.raises(BrokerError, match="unknown"):
        pg.execute()
    (row,) = repository(pg).reservations(pg.admission.id)
    completion = repository(pg).completion(row.id)
    assert completion and completion.disposition == "unknown" and completion.usage is None
    assert row.max_tokens == row.max_cost_minor == 32 and pg.transport.calls == 1


def test_sql_cross_envelope_and_budget_guard_cannot_be_bypassed(pg: Fixture) -> None:
    first = pg.service.reserve(pg.lease.credential, pg.admission.engine_instance, pg.body, uuid4())
    for changes in (
        {"envelope_digest": "f" * 64},
        {"input_bytes": first.input_bytes + 1},
        {"max_tokens": 1},
        {"max_cost_minor": 1},
        {"ordinal": 3},
        {"admission_id": uuid4()},
        {"lease_id": uuid4()},
    ):
        changed = first.model_copy(
            update={"id": uuid4(), "request_digest": uuid4().hex * 2, "ordinal": 2, **changes}
        )
        # Bypass the application lookup deliberately: this assertion exercises PostgreSQL itself.
        with pytest.raises(psycopg.Error), psycopg.connect(repository(pg).dsn) as c:
            event = uuid4()
            c.execute(
                "INSERT INTO platform_content.outbox(id,payload) VALUES (%s,'{}'::jsonb)", (event,)
            )
            c.execute(
                "INSERT INTO platform_content_provider.reservation "
                "(id,lease_id,admission_id,request_digest,envelope_digest,ordinal,max_tokens,"
                "max_cost_minor,input_bytes,trace_id,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    changed.id,
                    changed.lease_id,
                    changed.admission_id,
                    changed.request_digest,
                    changed.envelope_digest,
                    changed.ordinal,
                    changed.max_tokens,
                    changed.max_cost_minor,
                    changed.input_bytes,
                    changed.trace_id,
                    event,
                ),
            )
    assert repository(pg).reservations(pg.admission.id) == (first,)
    assert pg.transport.calls == pg.credentials.calls == 0


def test_cancel_no_claim_and_cancel_late_usage_are_different_facts(pg: Fixture) -> None:
    pg.transport.before_response = lambda: pg.service.cancel(
        pg.lease.credential, pg.admission.engine_instance, uuid4()
    )
    with pytest.raises(BrokerError, match="denied"):
        pg.execute()
    with psycopg.connect(repository(pg).dsn) as c:
        assert c.execute(
            "SELECT disposition,usage,response FROM platform_content_provider.completion"
        ).fetchone() == ("unknown", None, None)
        row = c.execute(
            "SELECT usage->>'cost_minor' FROM platform_content_provider.reconciliation"
        ).fetchone()
        assert row == ("4",)
    assert pg.transport.calls == 1


def test_sql_cancelled_cannot_have_a_claim_and_cannot_dispatch_after_cancel(pg: Fixture) -> None:
    r = pg.service.reserve(pg.lease.credential, pg.admission.engine_instance, pg.body, uuid4())
    pg.service.cancel(pg.lease.credential, pg.admission.engine_instance, uuid4())
    with pytest.raises(psycopg.Error), repository(pg).transaction():
        repository(pg).claim(r.id, uuid4())
    assert not repository(pg).claimed(r.id)
    result = repository(pg).completion(r.id)
    assert result and result.disposition == "cancelled"
    assert pg.transport.calls == 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("source_digest", "a" * 64),
        ("configuration_digest", "b" * 64),
        ("fence", None),
        ("state_revision", 1),
    ],
)
def test_sql_admission_parent_guard_retains_original(
    pg: Fixture, field: str, value: object
) -> None:
    original = pg.admission
    changed_context = original.context.model_copy(update={field: value})
    changed_policy = original.policy.model_copy(update={"id": uuid4()})
    forged = original.model_copy(
        update={
            "id": uuid4(),
            "context": changed_context,
            "policy": changed_policy,
            "engine_model_handle": uuid4().hex,
        }
    )
    with pytest.raises(psycopg.Error), repository(pg).transaction():
        repository(pg).save_policy(changed_policy, uuid4())
        repository(pg).save_admission(forged, uuid4())
    assert repository(pg).current_admission(original.context) == original


def test_known_excess_usage_is_accounted_and_withheld(pg: Fixture) -> None:
    pg.transport.reply = provider_response(pg.admission, tokens=40)
    with pytest.raises(BrokerError, match="denied"):
        pg.execute()
    (r,) = repository(pg).reservations(pg.admission.id)
    c = repository(pg).completion(r.id)
    assert c and c.usage and c.usage.cost_minor == 40 and c.disposition == "rejected"
    assert c.response is None


def test_all_facts_immutable_and_down_rejects_retained_history(pg: Fixture) -> None:
    pg.execute()
    dsn = repository(pg).dsn
    for table in ("policy", "admission", "lease", "reservation", "dispatch", "completion"):
        for operation in (
            f"UPDATE platform_content_provider.{table} SET event_id=event_id",
            f"DELETE FROM platform_content_provider.{table}",
        ):
            with pytest.raises(psycopg.Error), psycopg.connect(dsn) as c:
                c.execute(operation)
    with pytest.raises(psycopg.Error, match="retained"), psycopg.connect(dsn) as c:
        c.execute((PROPOSAL / "content_provider_broker_f.down.sql").read_text())
    assert pg.execute()
    assert pg.transport.calls == 1


def test_empty_proposal_up_down_roundtrip(live: LiveFixture) -> None:
    dsn = live.base.base.scenario.dsn
    with psycopg.connect(dsn) as c:
        c.execute((PROPOSAL / "content_provider_broker_f.up.sql").read_text())
        c.execute((PROPOSAL / "content_provider_broker_f.down.sql").read_text())
        assert c.execute("SELECT to_regnamespace('platform_content_provider')").fetchone() == (
            None,
        )


def test_current_file_disable_prevents_even_direct_sql_dispatch(pg: Fixture) -> None:
    r = pg.service.reserve(pg.lease.credential, pg.admission.engine_instance, pg.body, uuid4())
    with psycopg.connect(repository(pg).dsn) as c:
        event = uuid4()
        c.execute(
            "INSERT INTO platform_content.outbox(id,payload) VALUES (%s,'{}'::jsonb)", (event,)
        )
        c.execute(
            "UPDATE platform_content.file SET disabled=true,event_id=%s WHERE id=%s",
            (event, pg.admission.sources[0].id),
        )
    with pytest.raises(psycopg.Error), repository(pg).transaction():
        repository(pg).claim(r.id, uuid4())
    assert not repository(pg).claimed(r.id)
    assert pg.transport.calls == pg.credentials.calls == 0


@dataclass
class QueryFixture:
    value: Fixture
    command: LiveCommandRecord
    commands: PostgresLiveCommandRepository


def query_fixture(pg: Fixture, *, parent_query: str = "synthetic query") -> QueryFixture:
    ledger = repository(pg)
    commands = PostgresLiveCommandRepository(ledger.dsn)
    body = RetrieveLive(
        operation="retrieve",
        generation_id=pg.admission.context.generation_id,
        query=parent_query,
        limit=3,
        idempotency_key=uuid4(),
    )
    record = LiveCommandRecord(
        id=uuid4(),
        asset_id=pg.admission.context.asset_id,
        actor_id=pg.actor.id,
        trace_id=uuid4(),
        body=body,
        request_digest=digest(
            {"asset": pg.admission.context.asset_id, "body": body.model_dump(mode="json")}
        ),
        qualification_id=None,
        created_at=ledger.now(),
    )
    original = material()
    context = original.context.model_copy(
        update={
            **{
                k: v
                for k, v in pg.admission.context.model_dump().items()
                if k
                in {
                    "actor_id",
                    "asset_id",
                    "source_revision",
                    "generation_id",
                    "source_digest",
                    "configuration_digest",
                }
            },
            "command_id": record.id,
        }
    )
    policy = original.policy.model_copy(
        update={
            "owner_id": pg.actor.id,
            "asset_id": context.asset_id,
            "generation_id": context.generation_id,
        }
    )
    value = Admission.model_validate(
        {
            **original.model_dump(),
            "context": context,
            "policy": policy,
            "sources": pg.admission.sources,
        }
    )
    with ledger.transaction():
        commands.save_command(record)
        result = build(value, ledger)
    return QueryFixture(result, record, commands)


def test_query_admission_binds_exact_accepted_query_and_command_before_claim(pg: Fixture) -> None:
    q = query_fixture(pg)
    with q.value.repository.transaction():
        assert q.commands.claim(q.command)
    reply = q.value.execute()
    assert q.value.execute() == reply and q.value.transport.calls == 1
    assert q.value.service.completed(
        q.value.admission.context, subject=q.value.actor, trace_id=uuid4()
    )


def test_query_manifest_cannot_substitute_text_for_the_accepted_command(pg: Fixture) -> None:
    with pytest.raises(psycopg.Error, match="exact query envelope"):
        query_fixture(pg, parent_query="different accepted query")
    with psycopg.connect(repository(pg).dsn) as c:
        assert c.execute("SELECT count(*) FROM platform_content.live_command").fetchone() == (0,)
        assert c.execute("SELECT count(*) FROM platform_content_provider.admission").fetchone() == (
            1,
        )


def test_query_cannot_send_until_original_command_claim_commits(pg: Fixture) -> None:
    q = query_fixture(pg)
    with pytest.raises(psycopg.Error, match="dispatch closed"):
        q.value.execute()
    assert q.value.transport.calls == q.value.credentials.calls == 0
    (row,) = q.value.repository.reservations(q.value.admission.id)
    assert not q.value.repository.claimed(row.id)


def test_document_admission_cannot_outlive_original_claim(pg: Fixture) -> None:
    original = pg.admission
    assert original.expires_at < original.policy.expires_at
    policy = original.policy.model_copy(update={"id": uuid4()})
    changed = original.model_copy(
        update={
            "id": uuid4(),
            "policy": policy,
            "engine_model_handle": uuid4().hex,
            "expires_at": original.expires_at + timedelta(seconds=1),
        }
    )
    with pytest.raises(psycopg.Error, match="document parent"), repository(pg).transaction():
        repository(pg).save_policy(policy, uuid4())
        repository(pg).save_admission(changed, uuid4())
    assert pg.lease.lease.expires_at <= original.expires_at


@pytest.mark.parametrize("parent_expiry", [None, "expired"])
def test_missing_or_expired_parent_lease_cannot_admit(
    pg: Fixture, parent_expiry: str | None
) -> None:
    original = pg.admission
    revision = original.context.state_revision
    assert revision is not None
    policy = original.policy.model_copy(update={"id": uuid4()})
    context = original.context.model_copy(update={"state_revision": revision + 1})
    candidate = original.model_copy(
        update={
            "id": uuid4(),
            "policy": policy,
            "context": context,
            "engine_model_handle": uuid4().hex,
        }
    )
    # Deliberately malformed immutable parent fact in the owned fixture: F must not trust it.
    with pytest.raises(psycopg.Error, match="document parent"), repository(pg).transaction():
        with platform_connection(repository(pg).dsn) as c:
            old = c.execute(
                "SELECT state FROM platform_content.processing_journal "
                "WHERE intent_id=%s AND state_revision=%s",
                (context.target_id, revision),
            ).fetchone()
            assert old is not None
            state = {
                **old[0],
                "state_revision": revision + 1,
                "lease_until": None
                if parent_expiry is None
                else (datetime.now(UTC) - timedelta(seconds=1)).isoformat(),
            }
            event = uuid4()
            c.execute(
                "INSERT INTO platform_content.outbox(id,payload) VALUES (%s,'{}'::jsonb)", (event,)
            )
            c.execute(
                "INSERT INTO platform_content.processing_journal "
                "(intent_id,state_revision,action,state,disposition,actor_id,trace_id,"
                "command_key,request_digest,event_id) "
                "VALUES (%s,%s,'claim',%s,'applied',%s,%s,%s,%s,%s)",
                (
                    context.target_id,
                    revision + 1,
                    Jsonb(state),
                    pg.actor.id,
                    uuid4(),
                    uuid4(),
                    "f" * 64,
                    event,
                ),
            )
        repository(pg).save_policy(policy, uuid4())
        repository(pg).save_admission(candidate, uuid4())
    assert pg.transport.calls == pg.credentials.calls == 0


@pytest.mark.parametrize("escaped", [False, True])
def test_provider_secret_echo_never_reaches_owned_ledger(pg: Fixture, escaped: bool) -> None:
    value = json.loads(provider_response(pg.admission))
    value["id"] = "synthetic-provider-key"
    pg.transport.reply = canonical(value)
    if escaped:
        pg.transport.reply = pg.transport.reply.replace(
            b"synthetic-provider-key", b"\\u0073ynthetic-provider-key"
        )
    with pytest.raises(BrokerError, match="unknown"):
        pg.execute()
    with psycopg.connect(repository(pg).dsn) as c:
        assert c.execute(
            "SELECT disposition,usage,response FROM platform_content_provider.completion"
        ).fetchone() == ("unknown", None, None)
        assert c.execute(
            "SELECT count(*) FROM platform_content.outbox "
            "WHERE payload::text LIKE '%synthetic-provider-key%'"
        ).fetchone() == (0,)
    assert pg.transport.calls == pg.credentials.calls == 1
