"""Owned disposable PostgreSQL. G SQL guards and broker ledger, synthetic authority only."""

from collections.abc import Iterator
from dataclasses import dataclass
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
from test_content_provider_broker import material
from test_content_provider_workload_g import GFixture, seed

from agent_platform_api.content.domain import digest
from agent_platform_api.content.live_contracts import LiveCommandRecord, RetrieveLive
from agent_platform_api.content_provider.domain import (
    Admission,
    BrokerError,
    SourceFile,
    canonical,
    sha,
)
from agent_platform_api.content_provider.g_domain import (
    OwnerBudgetConfirmation,
    OwnerConsent,
    QualificationReceipt,
)
from agent_platform_api.content_provider.g_repository import PostgresWorkloadLedger
from agent_platform_api.content_provider.g_service import GWorkloadBroker
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.content_live_command_repository import (
    PostgresLiveCommandRepository,
)

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]
PROPOSAL = Path(__file__).resolve().parents[3] / "migrations/proposals"


@dataclass
class PG:
    f: GFixture
    r: PostgresWorkloadLedger
    command: LiveCommandRecord


@pytest.fixture
def gpg(live: LiveFixture) -> Iterator[PG]:
    dsn = live.base.base.scenario.dsn
    with psycopg.connect(dsn) as c:
        c.execute((PROPOSAL / "content_provider_broker_f.up.sql").read_text())
        c.execute((PROPOSAL / "content_provider_workload_g.up.sql").read_text())
    try:
        r = PostgresWorkloadLedger(dsn)
        old = material()
        context = old.context.model_copy(
            update={
                "actor_id": live.actor.id,
                "asset_id": live.asset,
                "generation_id": live.generation.id,
                "source_revision": live.generation.source_revision,
                "source_digest": live.generation.source_digest,
                "configuration_digest": live.generation.configuration_digest,
            }
        )
        policy = old.policy.model_copy(
            update={
                "owner_id": live.actor.id,
                "asset_id": live.asset,
                "generation_id": live.generation.id,
            }
        )
        value = Admission.model_validate(
            {
                **old.model_dump(),
                "context": context,
                "policy": policy,
                "sources": tuple(
                    SourceFile(id=s.file_id, sha256=s.sha256) for s in live.generation.sources
                ),
            }
        )
        f = seed(value)
        body = RetrieveLive(
            operation="retrieve",
            generation_id=live.generation.id,
            query="synthetic query",
            limit=3,
            idempotency_key=f.consent.offer.command_key,
        )
        assert context.command_id is not None
        command = LiveCommandRecord(
            id=context.command_id,
            asset_id=live.asset,
            actor_id=live.actor.id,
            trace_id=uuid4(),
            body=body,
            request_digest=digest({"asset": live.asset, "body": body.model_dump(mode="json")}),
            qualification_id=None,
            created_at=r.now(),
        )
        offer = f.consent.offer.model_copy(update={"request_digest": command.request_digest})
        consent = OwnerConsent.model_validate(
            {
                **f.consent.model_dump(),
                "offer": offer,
                "confirmed": OwnerBudgetConfirmation(
                    **offer.bounds.model_dump(), offer_digest=offer.digest()
                ),
            }
        )
        f.repository.facts[consent.id] = consent
        f.consent = consent
        with (
            event_context(actor_id=live.actor.id, actor_kind="human", trace_id=uuid4()),
            r.transaction(),
        ):
            PostgresLiveCommandRepository(dsn).save_command(command)
            for fact in f.repository.facts.values():
                r.retain(fact, live.actor.id, uuid4())
            r.save_policy(f.admission.policy, uuid4())
            r.save_admission(f.admission, uuid4())
            r.save_lease(f.lease, uuid4())
            r.save_link(
                f.admission.id,
                consent.id,
                f.binding.id,
                f.manifest.id,
                f.lease.id,
                live.actor.id,
                uuid4(),
            )
            for owned in f.repository.owners.values():
                r.own(owned, live.actor.id)
        with (
            event_context(actor_id=live.actor.id, actor_kind="human", trace_id=uuid4()),
            r.transaction(),
        ):
            assert PostgresLiveCommandRepository(dsn).claim(command)
        f.service = GWorkloadBroker(
            r, authority=f.authority, credentials=f.secrets, transport=f.transport
        )
        yield PG(f, r, command)
    finally:
        # Only the positive-owned temporary DB fixture, never retained TEST rollback.
        with psycopg.connect(dsn) as c:
            c.execute("DROP SCHEMA platform_content_provider CASCADE")


def test_g_sql_compiles_empty_up_down_and_restores_original_guard(live: LiveFixture):
    dsn = live.base.base.scenario.dsn
    with psycopg.connect(dsn) as c:
        c.execute((PROPOSAL / "content_provider_broker_f.up.sql").read_text())
        before = c.execute(
            "SELECT pg_get_functiondef('platform_content_provider.guard_admission()'::regprocedure)"
        ).fetchone()
        c.execute((PROPOSAL / "content_provider_workload_g.up.sql").read_text())
        c.execute((PROPOSAL / "content_provider_workload_g.down.sql").read_text())
        assert (
            c.execute(
                "SELECT pg_get_functiondef("
                "'platform_content_provider.guard_admission()'::regprocedure)"
            ).fetchone()
            == before
        )
        c.execute((PROPOSAL / "content_provider_broker_f.down.sql").read_text())


def test_permanent_match_real_sql_single_effect_replay_restart(gpg: PG):
    f = gpg.f
    first = f.execute()
    f.service = GWorkloadBroker(
        PostgresWorkloadLedger(gpg.r.dsn),
        authority=f.authority,
        credentials=f.secrets,
        transport=f.transport,
    )
    assert f.execute() == first and f.transport.calls == f.secrets.calls == 1
    with psycopg.connect(gpg.r.dsn) as c:
        assert c.execute(
            "SELECT (SELECT count(*) FROM platform_content_provider.g_ownership),"
            "(SELECT count(*) FROM platform_content_provider.dispatch),"
            "(SELECT count(*) FROM platform_content_provider.completion)"
        ).fetchone() == (1, 1, 1)


def test_unknown_retry_never_rebinds_or_resends(gpg: PG):
    f = gpg.f
    f.transport.fail = True
    with pytest.raises(BrokerError, match="unknown"):
        f.execute()
    with pytest.raises(BrokerError, match="unknown"):
        f.execute()
    assert f.transport.calls == f.secrets.calls == 1
    with psycopg.connect(gpg.r.dsn) as c:
        assert c.execute(
            "SELECT disposition,usage FROM platform_content_provider.completion"
        ).fetchone() == ("unknown", None)


@pytest.mark.parametrize(
    "operation",
    [
        "UPDATE platform_content_provider.g_ownership SET payload=payload",
        "DELETE FROM platform_content_provider.g_ownership",
        "UPDATE platform_content_provider.g_consent SET payload=payload",
        "DELETE FROM platform_content_provider.g_incarnation",
    ],
)
def test_tombstones_and_authority_are_immutable(gpg: PG, operation: str):
    with pytest.raises(psycopg.Error, match="retained"), psycopg.connect(gpg.r.dsn) as c:
        c.execute(operation)


def test_cross_envelope_direct_sql_is_rejected(gpg: PG):
    old = next(iter(gpg.f.repository.owners.values()))
    forged = old.model_copy(update={"match_digest": "0" * 64, "envelope_digest": "1" * 64})
    with pytest.raises(psycopg.Error, match="ownership"), psycopg.connect(gpg.r.dsn) as c:
        event = uuid4()
        c.execute(
            "INSERT INTO platform_content.outbox(id,payload) VALUES (%s,'{}'::jsonb)",
            (event,),
        )
        c.execute(
            "INSERT INTO platform_content_provider.g_ownership"
            "(incarnation_id,match_digest,admission_id,payload,event_id) "
            "VALUES(%s,%s,%s,%s,%s)",
            (
                forged.incarnation_id,
                forged.match_digest,
                forged.admission_id,
                Jsonb(forged.model_dump(mode="json")),
                event,
            ),
        )


def test_ceiling_allocation_cannot_be_reset_with_a_new_consent(gpg: PG):
    old = gpg.f.consent
    offer = old.offer.model_copy(update={"command_key": uuid4()})
    fresh = OwnerConsent.model_validate(
        {
            **old.model_dump(),
            "id": uuid4(),
            "offer": offer,
            "confirmed": OwnerBudgetConfirmation(
                **offer.bounds.model_dump(), offer_digest=offer.digest()
            ),
            "policy": old.policy.model_copy(update={"id": uuid4()}),
        }
    )
    with (
        pytest.raises(psycopg.Error, match="ceiling exhausted"),
        event_context(actor_id=offer.actor_id, actor_kind="human", trace_id=uuid4()),
        gpg.r.transaction(),
    ):
        gpg.r.retain(fresh, offer.actor_id, uuid4())
    assert gpg.r.consent_allocations(offer.ceiling.id) == (old,)


def test_down_preserves_history(gpg: PG):
    with pytest.raises(psycopg.Error, match="retained G"), psycopg.connect(gpg.r.dsn) as c:
        c.execute((PROPOSAL / "content_provider_workload_g.down.sql").read_text())
    assert gpg.f.execute()


def test_python_sql_canonical_ref_exact(gpg: PG):
    value = {"中文": ["abc", '引号"换行\n', 123, True, None], "a": {"x": 2}}
    with psycopg.connect(gpg.r.dsn) as c:
        assert c.execute(
            "SELECT platform_content_provider.g_digest(%s)", (Jsonb(value),)
        ).fetchone() == (sha(canonical(value)),)


def test_direct_v2_admission_without_side_facts_cannot_commit(gpg: PG):
    f, r = gpg.f, gpg.r
    body = gpg.command.body.model_copy(update={"idempotency_key": uuid4()})
    command = gpg.command.model_copy(
        update={
            "id": uuid4(),
            "body": body,
            "request_digest": digest(
                {"asset": gpg.command.asset_id, "body": body.model_dump(mode="json")}
            ),
        }
    )
    identity = uuid4()
    value = f.admission.model_copy(
        update={
            "id": identity,
            "policy": f.admission.policy.model_copy(update={"id": uuid4()}),
            "context": f.admission.context.model_copy(update={"command_id": command.id}),
            "engine_model_handle": "gslot-" + identity.hex,
        }
    )
    with (
        pytest.raises(psycopg.Error, match="G missing side facts"),
        event_context(actor_id=command.actor_id, actor_kind="human", trace_id=uuid4()),
        r.transaction(),
    ):
        PostgresLiveCommandRepository(r.dsn).save_command(command)
        r.save_policy(value.policy, uuid4())
        r.save_admission(value, uuid4())
    assert r.existing(value.context) is None


@pytest.mark.parametrize(
    "field", ["kind", "subject_digest", "reviewer_id", "issued_at", "expires_at"]
)
def test_direct_null_qualification_rejected(gpg: PG, field: str):
    receipt = next(
        v for v in gpg.f.repository.facts.values() if isinstance(v, QualificationReceipt)
    )
    p = receipt.model_dump(mode="json")
    p.update(id=str(uuid4()))
    p[field] = None
    with (
        pytest.raises(psycopg.Error, match="G null required fact"),
        psycopg.connect(gpg.r.dsn) as c,
    ):
        event = uuid4()
        c.execute(
            "INSERT INTO platform_content.outbox(id,payload) VALUES(%s,'{}'::jsonb)", (event,)
        )
        c.execute(
            "INSERT INTO platform_content_provider.g_qualification(id,payload,event_id) "
            "VALUES(%s,%s,%s)",
            (p["id"], Jsonb(p), event),
        )
