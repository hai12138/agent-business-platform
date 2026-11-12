"""Live-equivalent ledger rows for an agent session step (admission, claim, completion)."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_postgres import DSN
from test_admission_guard_postgres import (
    Shared,
    _dump,
    agent_policy,
    openai_configuration,
    openai_options,
    start_as_requester,
)
from test_agent_session_guard_postgres import *  # noqa: F403 -- provider ledger fixture chain
from test_analyst_provider_postgres import Case

from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_boundary import (
    AGENT_INTENT_EXECUTION_PROFILE,
    AGENT_SESSION_EXECUTION_PROFILE,
    AGENT_SESSION_MAX_INPUT_BYTES,
    AGENT_SESSION_MAX_OUTPUT_BYTES,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_execution.domain import (
    ProviderAdmission,
    ProviderClaim,
    ProviderCompletion,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

STUBS = """
CREATE SCHEMA IF NOT EXISTS platform_conversation;
CREATE TABLE platform_conversation.turns (id uuid PRIMARY KEY, revision bigint, status text);
CREATE TABLE platform_conversation.session_runs (
    id uuid PRIMARY KEY, turn_id uuid, turn_revision bigint, agent_version_id uuid, owner_id uuid);
CREATE TABLE platform_conversation.session_steps (id uuid PRIMARY KEY, run_id uuid);
CREATE TABLE platform_conversation.session_run_endings (run_id uuid PRIMARY KEY);
"""
UNSTUB = """
DROP TABLE platform_conversation.session_run_endings, platform_conversation.session_steps,
    platform_conversation.session_runs, platform_conversation.turns;
"""


class Session:
    def __init__(self, dsn: str, shared: Shared, policy: UUID) -> None:
        self.dsn, self.shared, self.policy = dsn, shared, policy
        self.turn, self.run, self.step, self.version = uuid4(), uuid4(), uuid4(), uuid4()


@pytest.fixture
def session_step(session_routed: Case) -> Iterator[Session]:
    dsn = session_routed.ledger.source.source.dsn
    shared = start_as_requester(session_routed)
    policy = agent_policy(shared)
    session = Session(dsn, shared, policy)
    agent = uuid4()
    version_payload = {
        "id": str(session.version),
        "agent_id": str(agent),
        "revision": 1,
        "integrity_hash": "a" * 64,
        "actor_id": str(shared.requester),
        "capabilities": [],
        "configuration": {"model_policy": {"resource_id": str(policy), "version": "1"}},
    }
    with psycopg.connect(dsn) as connection:
        connection.execute(STUBS)
        connection.execute("SET session_replication_role = replica")
        connection.execute(
            "INSERT INTO platform_agent.versions (id,agent_id,revision,hash,actor_id,payload) "
            "VALUES (%s,%s,1,%s,%s,%s)",
            (session.version, agent, "a" * 64, shared.requester, Jsonb(version_payload)),
        )
        connection.execute(
            "INSERT INTO platform_conversation.turns VALUES (%s,2,'routing')", (session.turn,)
        )
        connection.execute(
            "INSERT INTO platform_conversation.session_runs VALUES (%s,%s,2,%s,%s)",
            (session.run, session.turn, session.version, shared.requester),
        )
        connection.execute(
            "INSERT INTO platform_conversation.session_steps VALUES (%s,%s)",
            (session.step, session.run),
        )
    try:
        yield session
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute("SET session_replication_role = replica")
            connection.execute(
                "DELETE FROM platform_provider_execution.completion WHERE claim_id IN "
                "(SELECT id FROM platform_provider_execution.claim "
                "WHERE source='agent_session_step')"
            )
            connection.execute(
                "DELETE FROM platform_provider_execution.claim WHERE source='agent_session_step'"
            )
            connection.execute(
                "DELETE FROM platform_agent.versions WHERE id=%s", (session.version,)
            )
            connection.execute(UNSTUB)


def session_admission(
    session: Session, *, profile: str = AGENT_SESSION_EXECUTION_PROFILE, **changes: Any
) -> ProviderAdmission:
    old = session.shared.case.ledger.admission
    identity = uuid4()
    evidence = old.configuration.evidence.model_copy(
        update={
            "pool": "agent_runtime",
            "task": "intent_classification",
            "policy": ResourceReference(resource_id=session.policy, version="1"),
            "approval": ResourceReference(resource_id=identity, version="1"),
        }
    )
    session_profile = profile == AGENT_SESSION_EXECUTION_PROFILE
    configuration = openai_configuration() | {
        "openai_compatible": openai_options(max_tokens=1024),
        "max_cost_minor_units": 10,
    }
    config = ProviderOperatorConfiguration.model_validate(
        old.configuration.model_dump()
        | {
            "evidence": evidence.model_dump(),
            "budget_reference": ResourceReference(resource_id=uuid4(), version="1").model_dump(),
            "execution_profile": profile,
            "allowed_context": "agent-session-context/1" if session_profile else "agent-context/1",
            "timeout_seconds": 60,
            "max_input_bytes": AGENT_SESSION_MAX_INPUT_BYTES if session_profile else 131072,
            "max_output_bytes": AGENT_SESSION_MAX_OUTPUT_BYTES if session_profile else 65536,
        }
        | {key: _dump(value) for key, value in configuration.items()}
    )
    return ProviderAdmission.model_validate(
        old.model_dump()
        | {
            "id": identity,
            "policy_id": session.policy,
            "policy_revision": 1,
            "attempt_limit": 1,
            "configuration": config,
        }
        | changes
    )


def claim_for(admission: ProviderAdmission, session: Session, **changes: Any) -> ProviderClaim:
    egress = session.shared.case.ledger.repository
    with psycopg.connect(session.dsn) as connection:
        rows = connection.execute(
            "SELECT id,revision FROM platform_egress.policies "
            "WHERE payload->>'environment'='TEST' AND payload->>'scope'='platform'"
        ).fetchall()
    assert egress is not None
    values: dict[str, Any] = {
        "id": session.step,
        "admission_id": admission.id,
        "owner_id": admission.owner_id,
        "requested_by": session.shared.requester,
        "source": "agent_session_step",
        "source_id": session.step,
        "business_id": None,
        "context_hash": "a" * 64,
        "evidence_hash": snapshot_hash(admission.configuration.evidence.model_dump(mode="json")),
        "reserved_minor_units": admission.configuration.max_cost_minor_units,
        "egress_revisions": tuple((row[0], int(row[1])) for row in rows),
        "created_at": datetime.now(UTC),
        "trace_id": uuid4(),
    }
    return ProviderClaim.model_validate(values | changes)


def test_session_admission_claim_and_completion_are_accepted_for_a_real_step(
    session_step: Session,
) -> None:
    repository = session_step.shared.case.ledger.repository
    admission = session_admission(session_step)
    repository.admit(admission)
    claim = claim_for(admission, session_step)
    assert repository.reserve(claim)
    repository.complete(
        ProviderCompletion(
            claim_id=claim.id,
            status="passed",
            evidence_kind="real_provider",
            cost_minor_units=1,
            input_tokens=100,
            output_tokens=10,
            output_hash="b" * 64,
            completed_at=datetime.now(UTC),
            trace_id=claim.trace_id,
        )
    )
    assert repository.completion(claim.id) is not None


def test_wrong_requester_profile_source_or_step_are_rejected(session_step: Session) -> None:
    repository = session_step.shared.case.ledger.repository
    admission = session_admission(session_step)
    repository.admit(admission)
    with pytest.raises(psycopg.Error):
        repository.reserve(claim_for(admission, session_step, requested_by=uuid4()))
    other = uuid4()
    with pytest.raises(psycopg.Error):
        repository.reserve(claim_for(admission, session_step, id=other, source_id=other))
    with pytest.raises(psycopg.Error):
        repository.reserve(claim_for(admission, session_step, source="agent_intent"))
    intent = session_admission(session_step, profile=AGENT_INTENT_EXECUTION_PROFILE)
    repository.admit(intent)
    with pytest.raises(psycopg.Error):
        repository.reserve(claim_for(intent, session_step))
    with psycopg.connect(session_step.dsn) as connection:
        connection.execute("SET session_replication_role = replica")
        connection.execute(
            "INSERT INTO platform_conversation.session_run_endings VALUES (%s)", (session_step.run,)
        )
    with pytest.raises(psycopg.Error):
        repository.reserve(claim_for(admission, session_step))
