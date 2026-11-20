"""Actual owned PostgreSQL transactions; only provider output is synthetic."""

import json
from collections.abc import Iterator
from dataclasses import replace
from hashlib import sha256
from typing import Any

import psycopg
import pytest
from test_access_http import secured as secured
from test_agent_assembly import agent_database as agent_database
from test_analyst_provider_postgres import Case
from test_analyst_provider_postgres import provider_case as provider_case
from test_analyst_question_generation import questions
from test_analyst_service import analyst_database as analyst_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_credentials_postgres import integrated as integrated
from test_model_governance_http import scenario as scenario
from test_provider_execution_postgres import ledger as ledger
from test_runtime_postgres import runtime_database as runtime_database
from tools.analyst_owned_postgres import owned_postgres

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystError,
    ProviderAnalystTurn,
    ProviderQuestions,
    parse_provider_analyst_output,
)
from agent_platform_api.analyst.execution_status import execution_status
from agent_platform_api.analyst.guidance import ANALYST_GUIDANCE_RULES
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.analyst_lifecycle_migrations import (
    AnalystLifecycleMigrationRunner,
)
from agent_platform_api.persistence.analyst_provider_migrations import (
    AnalystProviderMigrationRunner,
)
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner
from agent_platform_api.provider_http import ProviderUsageResult

pytestmark = pytest.mark.integration


@pytest.fixture
def database(request: pytest.FixtureRequest) -> Iterator[str]:
    with owned_postgres() as target:
        dsn = target.dsn
        request.node.user_properties.append(("owned_postgres", json.dumps({
            "container_id": target.container_id, "port": target.port, "volume": target.volume,
            "name": target.name, "owner": target.owner, "image_id": target.image_id,
        })))
        runners: tuple[
            MigrationRunner | OrganizationMigrationRunner
            | RoleMigrationRunner | AccessMigrationRunner,
            ...,
        ] = (
            MigrationRunner(dsn), OrganizationMigrationRunner(dsn),
            RoleMigrationRunner(dsn), AccessMigrationRunner(dsn),
        )
        for runner in runners:
            runner.up()
        try:
            yield dsn
        finally:
            for runner in reversed(runners):
                runner.down()


@pytest.fixture
def analyst_lifecycle_database(analyst_database: str) -> Iterator[str]:  # noqa: F811
    # The legacy fixture's cleanup uses a global fixed-port DSN; this one never does.
    runner = AnalystLifecycleMigrationRunner(analyst_database)
    runner.up()
    try:
        yield analyst_database
    finally:
        runner.down()


def question_response(options: int | None = 2) -> dict[str, Any]:
    response = questions(options)
    response["questions"][0] = "问题𠮷：采用哪种办理方式？（虚构）"
    if options is not None:
        response["question_set"]["items"][0]["question"] = response["questions"][0]
        if options:
            response["question_set"]["items"][0]["options"][0]["description"] = "说明𠮷（虚构）"
    return response


@pytest.fixture
def question_case(
    provider_case: Case, monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest,
) -> Case:
    response = question_response(getattr(request, "param", 2))
    original = provider_case.transport.run

    def run(*args: Any, **kwargs: Any) -> ProviderUsageResult:
        usage = original(*args, **kwargs)
        parsed = parse_provider_analyst_output(json.dumps(response, ensure_ascii=False))
        return replace(usage, output=parsed.model_dump(mode="json"))

    monkeypatch.setattr(provider_case.transport, "run", run)
    return provider_case


@pytest.mark.parametrize(
    "question_case,options", [(None, None), (0, 0), (2, 2)],
    indirect=["question_case"], ids=["legacy", "free", "rich"],
)
def test_owned_postgres_questions_commit_full_evidence_without_draft_changes(
    question_case: Case, options: int | None,
) -> None:
    v = question_case
    dsn = v.ledger.source.source.dsn
    assert v.admission.business_id is not None
    business_id = v.admission.business_id
    before = v.service.modeling.get(business_id)
    history = v.service.modeling.history(business_id)
    business_events = v.service.modeling.events(business_id)
    accepted = v.service.repository.turn(v.conversation, v.turn)
    original_messages = v.service.repository.messages(v.conversation)
    result = v.worker.run(v.conversation, v.turn)
    assert isinstance(result, ProviderAnalystTurn) and (result.status, result.revision) == (
        "questions", 3,
    )
    retained = result.provider_result
    assert retained is not None and isinstance(retained.response, ProviderQuestions)
    response = question_response(options)
    assert retained.response.model_dump(mode="json") == response
    assert result.questions == tuple(response["questions"]) and result.proposal_id is None
    assert result.job.context.modeling_guidance is not None
    assert result.job.context.modeling_guidance.version == "analyst-modeling-guidance/6"
    assert result.job.context.modeling_guidance.rules == ANALYST_GUIDANCE_RULES
    assert json.loads(result.job.context_canonical) == result.job.context.model_dump(mode="json")
    assert result.job.context_hash == snapshot_hash(result.job.context.model_dump(mode="json"))
    assert result.job.context_hash == v.admission.approved_context_hash
    assert retained.output_canonical == json.dumps(
        {"output": response}, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    serialized = retained.model_dump(mode="json")
    assert result.provider_result_canonical == json.dumps(
        serialized, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
    )
    assert result.result_hash == snapshot_hash(serialized)
    claim = v.ledger.repository.claim(result.job.id)
    receipt = v.ledger.repository.completion(result.job.id)
    assert claim is not None and receipt is not None and receipt.status == "passed"
    assert claim.source == "analyst_job" and claim.source_id == result.job.id
    assert claim.admission_id == v.admission.id and claim.owner_id == result.owner_id
    assert claim.business_id == business_id and claim.context_hash == result.job.context_hash
    assert claim.evidence_hash == snapshot_hash(
        v.admission.configuration.evidence.model_dump(mode="json")
    )
    assert receipt.claim_id == retained.receipt.claim_id == retained.job_id == result.job.id
    assert receipt.output_hash == sha256(retained.output_canonical.encode()).hexdigest()
    assert receipt.evidence_kind == retained.receipt.evidence_kind == result.evidence_kind == (
        "synthetic_transport"
    )
    assert (receipt.cost_minor_units, receipt.input_tokens, receipt.output_tokens) == (5, 2, 3)
    assert v.ledger.repository.usage(v.admission.id) == (1, 5)
    assert execution_status(result, v.ledger.repository).execution_state == "completed"
    messages = v.service.repository.messages(v.conversation)
    assert messages[:-1] == original_messages and len(messages) == 2
    assistant = messages[-1]
    assert (assistant.role, assistant.turn_id, assistant.owner_id) == (
        "assistant", result.id, result.owner_id,
    )
    assert assistant.text == "\n".join(result.questions)
    events = v.service.repository.events(v.conversation)
    assert [event.operation for event in events] == [
        "analyst.created", "analyst.accepted", "analyst.generating", "analyst.questions",
    ]
    assert [(event.turn_id, event.revision) for event in events[1:]] == [
        (v.turn, 1), (v.turn, 2), (v.turn, 3),
    ]
    assert events[-1].owner_id == result.owner_id and events[-1].trace_id == result.trace_id
    with psycopg.connect(dsn) as connection:
        revisions = connection.execute(
            "SELECT revision,payload FROM platform_business.analyst_turn_revisions "
            "WHERE turn_id=%s ORDER BY revision", (v.turn,),
        ).fetchall()
        assert [row[0] for row in revisions] == [1, 2, 3]
        assert revisions[0][1] == accepted.model_dump(mode="json")
        generating = ProviderAnalystTurn.model_validate(revisions[1][1])
        assert generating.status == "generating" and generating.job == result.job
        assert generating.provider_result is None and generating.questions == ()
        assert revisions[2][1] == result.model_dump(mode="json")
        outbox = connection.execute(
            "SELECT operation,claim_id,owner_id,trace_id FROM platform_provider_execution.outbox "
            "WHERE admission_id=%s ORDER BY sequence", (v.admission.id,),
        ).fetchall()
        assert outbox == [
            ("admitted", None, result.owner_id, v.admission.trace_id),
            ("reserved", claim.id, result.owner_id, claim.trace_id),
            ("completed", claim.id, result.owner_id, receipt.trace_id),
        ]
    modeling = ModelingService(PostgresBusinessRepository(dsn))
    repository = PostgresAnalystRepository(dsn)
    access = v.ledger.source.source.secured.access
    reloaded = AnalystApplication(ModelingApplication(access, modeling), repository)
    with access.authenticated("reader-token"):
        assert reloaded.get_turn(v.conversation, v.turn) == result
        assert reloaded.messages(v.conversation) == messages
    assert repository.events(v.conversation) == events
    assert modeling.get(business_id) == before and modeling.history(business_id) == history
    assert modeling.events(business_id) == business_events
    assert modeling.proposals(business_id) == () and modeling.versions(business_id) == ()
    with pytest.raises(AnalystError, match="analyst_turn_not_accepted"):
        v.worker.run(v.conversation, v.turn)
    assert v.worker.run_once() == () and v.transport.sent == 1
    with pytest.raises(psycopg.errors.CheckViolation, match="retained provider Analyst history"):
        AnalystProviderMigrationRunner(dsn).down()
    assert repository.turn(v.conversation, v.turn) == result
    assert v.ledger.repository.completion(result.job.id) == receipt
