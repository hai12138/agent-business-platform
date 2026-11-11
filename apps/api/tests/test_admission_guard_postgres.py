"""A9 shared-credential admission/claim guards and openai-compatible/1 on actual PostgreSQL.

The fixture layers the final guard text (0071, 0072, the 0073 source guard and 0082) on the
Analyst provider fixture, then runs the Analyst as a person who is NOT the credential
custodian. Provider execution uses only injected synthetic transport; no network is opened.

Earlier Analyst/provider PostgreSQL fixtures never separated the custodian from the
business owner (one person did both) and applied the pre-0071 guard text, so the A9
owner split was never exercised against the guards that gate admission and claim.
"""

import hashlib
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_analyst_provider_postgres import AnalystSynthetic, Case
from test_analyst_provider_postgres import agent_database as agent_database
from test_analyst_provider_postgres import analyst_database as analyst_database
from test_analyst_provider_postgres import analyst_lifecycle_database as analyst_lifecycle_database
from test_analyst_provider_postgres import integrated as integrated
from test_analyst_provider_postgres import ledger as ledger
from test_analyst_provider_postgres import modeling_database as modeling_database
from test_analyst_provider_postgres import provider_case as provider_case
from test_analyst_provider_postgres import publication_database as publication_database
from test_analyst_provider_postgres import runtime_database as runtime_database
from test_analyst_provider_postgres import scenario as scenario
from test_analyst_provider_postgres import secured as secured

from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.analyst.domain import (
    AnalystMessageRequest,
    AnalystStart,
    ProviderAnalystTurn,
)
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.model_governance.domain import PolicyConfiguration
from agent_platform_api.persistence.admission_guard_migrations import (
    AdmissionGuardMigrationRunner,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.provider_boundary import (
    AGENT_INTENT_EXECUTION_PROFILE,
    AGENT_INTENT_MAX_INPUT_BYTES,
    AGENT_INTENT_MAX_OUTPUT_BYTES,
    ProviderOperatorConfiguration,
)
from agent_platform_api.provider_execution import repository as provider_repository
from agent_platform_api.provider_execution.domain import ProviderAdmission
from agent_platform_api.provider_execution.service import ProviderExecutionService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def source_guard_statement() -> str:
    text = (MIGRATION_ROOT / "0073_agent_intent_real_provider.up.sql").read_text(encoding="utf-8")
    start = text.index("CREATE OR REPLACE FUNCTION platform_provider_execution.source_guard()")
    return text[start:]


@pytest.fixture
def final(provider_case: Case) -> Iterator[Case]:
    dsn = provider_case.ledger.source.source.dsn
    with psycopg.connect(dsn) as connection:
        for name in ("0071_model_configuration_binding", "0072_encrypted_model_credentials"):
            connection.execute((MIGRATION_ROOT / f"{name}.up.sql").read_text(encoding="utf-8"))
        connection.execute(source_guard_statement())
    AdmissionGuardMigrationRunner(dsn).up()
    try:
        yield provider_case
    finally:
        AdmissionGuardMigrationRunner(dsn).down()
        with psycopg.connect(dsn) as connection:
            for name in ("0072_encrypted_model_credentials", "0071_model_configuration_binding"):
                connection.execute(
                    (MIGRATION_ROOT / f"{name}.down.sql").read_text(encoding="utf-8")
                )


@dataclass
class Shared:
    case: Case
    conversation: UUID
    turn: UUID
    business: UUID
    context_hash: str
    custodian: UUID
    requester: UUID
    service: ProviderAnalystService


def start_as_requester(v: Case) -> Shared:
    """Analyst conversation owned by the admin; the credential custodian is the reader."""
    secured = v.ledger.source.source.secured
    scenario_role = v.ledger.source.source.role
    secured.roles.assign_user(scenario_role, secured.admin_id)
    modeler = next(r for r in secured.roles.list_roles() if r.code == "analyst-modeler")
    secured.roles.assign_user(modeler.id, secured.admin_id)
    with secured.access.authenticated("admin-token"):
        conversation = v.app.start(
            AnalystStart(
                name="Shared credential",
                goal="Clarify synthetic facts",
                channel="web",
                idempotency_key="shared-start",
            )
        )
        turn = v.app.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="shared-message",
                text="Which synthetic fact is missing?",
            ),
        )
    context = v.service.context(conversation, turn.id)
    assert v.ledger.source.subject.id == secured.reader_id != secured.admin_id
    return Shared(
        v,
        conversation.id,
        turn.id,
        conversation.business_id,
        snapshot_hash(context.model_dump(mode="json")),
        secured.reader_id,
        secured.admin_id,
        v.service,
    )


def admission_for(
    shared: Shared,
    *,
    revision: int = 1,
    business: UUID | None | str = "own",
    context_hash: str | None = None,
    configuration: dict[str, Any] | None = None,
    payload: dict[str, Any] | None = None,
) -> ProviderAdmission:
    old = shared.case.ledger.admission
    identity = uuid4()
    evidence = old.configuration.evidence.model_copy(
        update={"approval": ResourceReference(resource_id=identity, version="1")}
    )
    values = {
        "evidence": evidence,
        "budget_reference": ResourceReference(resource_id=uuid4(), version="1"),
        "max_input_bytes": 16384,
    } | (configuration or {})
    config = ProviderOperatorConfiguration.model_validate(
        old.configuration.model_dump() | {k: _dump(v) for k, v in values.items()}
    )
    chosen = shared.business if business == "own" else business
    return ProviderAdmission.model_validate(
        old.model_dump()
        | {
            "id": identity,
            "business_id": chosen,
            "business_revision": None if chosen is None else revision,
            "approved_context_hash": None
            if chosen is None
            else (context_hash or shared.context_hash),
            "configuration": config,
        }
        | (payload or {})
    )


def _dump(value: Any) -> Any:
    return value.model_dump() if hasattr(value, "model_dump") else value


def grant_business_egress(shared: Shared) -> None:
    v = shared.case.ledger
    PostgresEgressRepository(v.source.source.dsn).save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="business",
            business_id=shared.business,
            environment="TEST",
            destinations=v.egress.destinations,
            classifications=("Public",),
        ),
        expected=None,
        actor_id=v.source.subject.id,
        trace_id=uuid4(),
    )


@pytest.mark.parametrize("protocol", ["s5-structured-json/1", "openai-compatible/1"])
def test_non_custodian_requester_admission_and_run_analyst_persist(
    final: Case, protocol: str
) -> None:
    shared = start_as_requester(final)
    grant_business_egress(shared)
    admission = admission_for(
        shared, configuration=openai_configuration() if protocol.startswith("openai") else None
    )
    assert admission.owner_id == shared.custodian != shared.requester
    transport = AnalystSynthetic()
    final.ledger.repository.admit(admission)
    secured = final.ledger.source.source.secured
    execution = ProviderExecutionService(
        final.ledger.repository,
        final.ledger.source.service,
        secured.access,
        final.ledger.source.source.service.repository,
        PostgresEgressRepository(final.ledger.source.source.dsn),
        admitted_ids=frozenset({admission.id}),
        transport=transport,
    )
    worker = ProviderAnalystWorker(
        final.service, secured.access, execution, admissions={shared.turn: admission.id}
    )
    worker.environment = "TEST"
    result = worker.run(shared.conversation, shared.turn)
    assert isinstance(result, ProviderAnalystTurn) and result.status == "questions"
    assert transport.sent == 1
    with psycopg.connect(final.ledger.source.source.dsn) as connection:
        row = connection.execute(
            "SELECT owner_id, requested_by FROM platform_provider_execution.claim WHERE id = %s",
            (result.job.id,),
        ).fetchone()
    assert row == (shared.custodian, shared.requester)


def tamper_admission(
    monkeypatch: pytest.MonkeyPatch, mutate: Callable[[dict[str, Any]], None]
) -> None:
    original = provider_repository._encoded

    def tampered(record: Any) -> tuple[Jsonb, str, str]:
        if not isinstance(record, ProviderAdmission):
            return original(record)
        data = record.model_dump(mode="json")
        mutate(data)
        canonical = json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
        return Jsonb(data), canonical, hashlib.sha256(canonical.encode()).hexdigest()

    monkeypatch.setattr(provider_repository, "_encoded", tampered)


def test_business_admission_still_requires_exact_business_revision_and_existence(
    final: Case,
) -> None:
    shared = start_as_requester(final)
    repository = final.ledger.repository
    for case in ({"revision": 2}, {"business": uuid4()}):
        with pytest.raises(
            psycopg.errors.CheckViolation, match="provider business admission mismatch"
        ):
            repository.admit(admission_for(shared, **case))
    repository.admit(admission_for(shared))


def test_business_admission_database_rejects_malformed_context_hash(
    final: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = start_as_requester(final)
    admission = admission_for(shared)
    tamper_admission(monkeypatch, lambda data: data.update(approved_context_hash="g" * 64))
    with pytest.raises(psycopg.errors.CheckViolation, match="provider business admission mismatch"):
        final.ledger.repository.admit(admission)


_REMOVE = object()


def openai_options(**changes: Any) -> dict[str, Any]:
    return {
        "model_type": "Chat",
        "model": "example",
        "max_tokens": 1024,
        "input_minor_units_per_million": 2,
        "output_minor_units_per_million": 5,
        "price_reference": {"resource_id": uuid4(), "version": "1"},
        "price_valid_until": datetime.now(UTC) + timedelta(days=1),
        "json_mode": True,
    } | changes


def openai_configuration(**changes: Any) -> dict[str, Any]:
    return {
        "protocol": "openai-compatible/1",
        "deepseek": None,
        "openai_compatible": openai_options(**changes),
        "max_cost_minor_units": 10,
    }


def test_openai_compatible_analyst_admission_persists(final: Case) -> None:
    shared = start_as_requester(final)
    admission = admission_for(shared, configuration=openai_configuration())
    final.ledger.repository.admit(admission)
    assert final.ledger.repository.admission(admission.id) == admission


def set_option(key: str, value: Any) -> Callable[[dict[str, Any]], None]:
    def mutate(data: dict[str, Any]) -> None:
        options = data["configuration"]["openai_compatible"]
        if value is _REMOVE:
            del options[key]
        else:
            options[key] = value

    return mutate


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("model", "other"),
        ("max_tokens", 0),
        ("max_tokens", 393217),
        ("max_tokens", None),
        ("input_minor_units_per_million", 0),
        ("input_minor_units_per_million", 1000000001),
        ("output_minor_units_per_million", 1000000001),
        ("output_minor_units_per_million", None),
        ("json_mode", "yes"),
        ("model_type", "Vision"),
        ("price_reference", _REMOVE),
        ("unreviewed", 1),
        ("price_valid_until", "2020-01-01T00:00:00Z"),
    ],
)
def test_database_rejects_malformed_openai_compatible_options(
    final: Case, monkeypatch: pytest.MonkeyPatch, key: str, value: Any
) -> None:
    shared = start_as_requester(final)
    admission = admission_for(shared, configuration=openai_configuration())
    tamper_admission(monkeypatch, set_option(key, value))
    with pytest.raises(psycopg.errors.CheckViolation, match="provider (protocol|admission)"):
        final.ledger.repository.admit(admission)


def test_openai_compatible_registry_type_mismatch_rejected(final: Case) -> None:
    shared = start_as_requester(final)
    reranker = openai_configuration(
        model_type="Reranker", max_tokens=None, output_minor_units_per_million=None
    )
    with pytest.raises(psycopg.errors.CheckViolation, match="provider protocol unqualified"):
        final.ledger.repository.admit(
            admission_for(shared, configuration=reranker | {"allowed_context": "embedding-probe/1"})
        )


@pytest.mark.parametrize("ledger", ["deepseek"], indirect=True)
def test_deepseek_analyst_admission_unchanged(final: Case) -> None:
    from test_deepseek_protocol import configured

    shared = start_as_requester(final)
    repository = final.ledger.repository
    deepseek = configured().deepseek
    assert deepseek is not None
    good = {"protocol": "deepseek-chat/1", "deepseek": deepseek, "max_cost_minor_units": 10}
    repository.admit(admission_for(shared, configuration=good))
    with pytest.raises(psycopg.errors.CheckViolation, match="provider business admission mismatch"):
        repository.admit(admission_for(shared, revision=2, configuration=good))
    wrong_model = {"deepseek": deepseek.model_copy(update={"max_tokens": 393217})}
    with pytest.raises(ValueError):
        admission_for(shared, configuration=good | wrong_model)


def agent_policy(shared: Shared) -> UUID:
    ledger = shared.case.ledger
    old = ledger.admission
    scenario_ = ledger.source.source
    scenario_.grant(
        (
            *ledger.source.rules,
            PermissionPolicy(
                uuid4(),
                scenario_.role,
                PermissionDomain.PLATFORM,
                "update",
                "agent_definition",
                DecisionEffect.ALLOW,
                environment="TEST",
            ),
        )
    )
    governance = scenario_.service
    agent = governance.agents.create(
        AgentConfiguration(name="Synthetic agent"), ledger.source.subject.id, uuid4()
    )
    model = ResourceReference(resource_id=old.registry_id, version=str(old.registry_revision))
    parent = governance.save(
        PolicyConfiguration(
            name="Synthetic agent runtime parent",
            scope="platform",
            pool="agent_runtime",
            environment="TEST",
            bindings={"fast": model},
            data_location="cloud",
            cloud_fallback=False,
        ),
        "Synthetic agent parent",
        ledger.source.subject,
        uuid4(),
    )
    policy = governance.save(
        PolicyConfiguration(
            name="Synthetic agent policy",
            scope="agent",
            pool="agent_runtime",
            environment="TEST",
            agent_id=agent.id,
            parent_policy=ResourceReference(resource_id=parent.id, version="1"),
            bindings={"fast": model},
            data_location="cloud",
            cloud_fallback=False,
        ),
        "Synthetic agent admission",
        ledger.source.subject,
        uuid4(),
    )
    return policy.id


def agent_admission(
    shared: Shared, policy: UUID, configuration: dict[str, Any]
) -> ProviderAdmission:
    old = shared.case.ledger.admission
    identity = uuid4()
    evidence = old.configuration.evidence.model_copy(
        update={
            "pool": "agent_runtime",
            "task": "intent_classification",
            "policy": ResourceReference(resource_id=policy, version="1"),
            "approval": ResourceReference(resource_id=identity, version="1"),
        }
    )
    config = ProviderOperatorConfiguration.model_validate(
        old.configuration.model_dump()
        | {
            "evidence": evidence.model_dump(),
            "budget_reference": ResourceReference(resource_id=uuid4(), version="1").model_dump(),
            "execution_profile": AGENT_INTENT_EXECUTION_PROFILE,
            "allowed_context": "agent-context/1",
            "timeout_seconds": 60,
            "max_input_bytes": AGENT_INTENT_MAX_INPUT_BYTES,
            "max_output_bytes": AGENT_INTENT_MAX_OUTPUT_BYTES,
        }
        | {key: _dump(value) for key, value in configuration.items()}
    )
    return ProviderAdmission.model_validate(
        old.model_dump()
        | {
            "id": identity,
            "policy_id": policy,
            "policy_revision": 1,
            "attempt_limit": 1,
            "configuration": config,
        }
    )


def test_openai_compatible_agent_admission_persists_and_other_protocols_rejected(
    final: Case, monkeypatch: pytest.MonkeyPatch
) -> None:
    shared = start_as_requester(final)
    repository = final.ledger.repository
    agent_options = openai_options(max_tokens=1024)
    good = openai_configuration() | {"openai_compatible": agent_options, "max_cost_minor_units": 10}
    policy = agent_policy(shared)
    admission = agent_admission(shared, policy, good)
    repository.admit(admission)
    assert repository.admission(admission.id) == admission
    rejected = agent_admission(shared, policy, good)
    tamper_admission(
        monkeypatch, lambda data: data["configuration"].update(protocol="dashscope-compatible/1")
    )
    with pytest.raises(psycopg.errors.CheckViolation, match="provider admission source mismatch"):
        repository.admit(rejected)
