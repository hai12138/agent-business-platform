from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_http import SyntheticVerifier, access_request, bearer
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_authority import EntryAuthorityScenario
from test_agent_entry_authority import entry_authority as entry_authority
from test_agent_entry_configuration import entry_database as entry_database
from test_agent_invocation_integrity import stored_invocation as stored_invocation
from test_agent_invocations import agent_invocation_database as agent_invocation_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.router import IntentClassification
from agent_platform_api.agent.routing_evaluation_domain import (
    AgentRoutingEvaluationCase,
    AgentRoutingEvaluationRequest,
    AgentRoutingEvaluationResult,
)
from agent_platform_api.agent.routing_evaluation_worker import AgentRoutingEvaluationWorker
from agent_platform_api.agent.runtime_composition import (
    AgentRuntimeServices,
    build_agent_runtime_services,
)
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.main import create_app
from agent_platform_api.persistence.agent_routing_evaluation_migrations import (
    AgentRoutingEvaluationMigrationRunner,
)
from agent_platform_api.persistence.agent_runtime_evidence_migrations import (
    AgentRuntimeEvidenceMigrationRunner,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def routing_evaluation_database(agent_invocation_database: str) -> Iterator[str]:
    evidence = AgentRuntimeEvidenceMigrationRunner(agent_invocation_database)
    evaluation = AgentRoutingEvaluationMigrationRunner(agent_invocation_database)
    evidence.up()
    evaluation.up()
    try:
        yield agent_invocation_database
    finally:
        evaluation.down()
        evidence.down()


class ScriptedIntentModel:
    """Maps utterances to chosen publications; 'boom' simulates a provider failure."""

    def __init__(self) -> None:
        self.choices: dict[str, tuple[UUID, ...]] = {}
        self.seen: list[str] = []

    def classify(self, context: object) -> IntentClassification:
        text = context.layers[5].text  # type: ignore[attr-defined]
        self.seen.append(text)
        if text == "boom":
            raise RuntimeError("secret provider text")
        return IntentClassification(matching_publication_ids=self.choices.get(text, ()))


@dataclass
class Setup:
    scenario: EntryAuthorityScenario
    services: AgentRuntimeServices
    model: ScriptedIntentModel
    configuration_id: UUID
    revision: int
    publications: tuple[UUID, ...]
    app: object


def build(dsn: str, scenario: EntryAuthorityScenario) -> Setup:
    source, version = scenario.assembly.source, scenario.assembly.frozen
    owner = source.subject
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id,)),
            test_audience_user_ids=(owner.id,),
            channels=("web", "h5"),
        )
    )
    scenario.identities.bind_identity(
        platform_user_id=source.other.id, issuer="https://http.example.test", subject="admin"
    )
    policy = version.configuration.model_policy
    assert policy is not None
    model = ScriptedIntentModel()
    services = build_agent_runtime_services(
        dsn,
        source.services,
        scenario.administration,
        AgentTestModelPolicies((AgentTestModelBinding(policy, "eval-test-adapter", "1", model),)),
    )
    authority = source.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        ),
        agent_runtime_services=services,
    )
    return Setup(
        scenario,
        services,
        model,
        configured.id,
        configured.revision,
        version.configuration.publication_ids,
        app,
    )


def request_for(
    setup: Setup, cases: list[tuple[str, UUID | None]], key: str
) -> AgentRoutingEvaluationRequest:
    return AgentRoutingEvaluationRequest(
        expected_configuration_revision=setup.revision,
        channel="web",
        cases=tuple(
            AgentRoutingEvaluationCase(utterance=u, expected_publication_id=e) for u, e in cases
        ),
        idempotency_key=key,
    )


def count(dsn: str, table: str) -> int:
    with psycopg.connect(dsn) as connection:
        row = connection.execute(f"SELECT count(*) FROM {table}").fetchone()  # noqa: S608
    assert row is not None
    return int(row[0])


def test_request_admission_idempotency_validation_and_owner_only_read(
    routing_evaluation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    setup = build(routing_evaluation_database, entry_authority)
    owner = entry_authority.assembly.source.subject
    service = setup.services.routing_evaluations
    first = setup.publications[0]
    request = request_for(setup, [("查一下进度", first), ("今天天气怎么样", None)], "eval-1")

    run = service.request(setup.configuration_id, request, subject=owner, trace_id=uuid4())

    assert run.actor_id == owner.id and run.cases == request.cases
    assert run.capabilities == entry_authority.assembly.frozen.capabilities
    assert service.request(setup.configuration_id, request, subject=owner, trace_id=uuid4()) == run
    with pytest.raises(AgentError, match="routing_evaluation_idempotency_conflict"):
        service.request(
            setup.configuration_id,
            request_for(setup, [("别的话", first)], "eval-1"),
            subject=owner,
            trace_id=uuid4(),
        )
    for cases, code in (
        ([("a", first), ("a", None)], "routing_evaluation_duplicate_utterance"),
        ([("a", None), ("b", None)], "routing_evaluation_positive_case_required"),
        ([("a", uuid4())], "routing_evaluation_expected_capability_invalid"),
    ):
        with pytest.raises(AgentError, match=code):
            service.request(
                setup.configuration_id,
                request_for(setup, cases, "eval-bad"),
                subject=owner,
                trace_id=uuid4(),
            )
    # A retest repeats each failed case of its source run: repeated (and negative-only) utterances
    # pass the ordinary set rules; here it stops at the source run that is still running.
    retest = AgentRoutingEvaluationRequest(
        expected_configuration_revision=setup.revision, channel="web", idempotency_key="retest-1",
        cases=tuple(
            AgentRoutingEvaluationCase(utterance="今天天气怎么样", source_case_index=1)
            for _ in range(2)
        ),
        purpose="retest", retest_of=run.id,
    )  # fmt: skip
    with pytest.raises(AgentError, match="routing_evaluation_in_progress"):
        service.request(setup.configuration_id, retest, subject=owner, trace_id=uuid4())
    stale = request.model_copy(update={"expected_configuration_revision": setup.revision + 1})
    with pytest.raises(AgentError, match="agent_runtime_revision_conflict"):
        service.request(
            setup.configuration_id,
            stale.model_copy(update={"idempotency_key": "s"}),
            subject=owner,
            trace_id=uuid4(),
        )
    readback = service.read(run.id, subject=owner, trace_id=uuid4())
    assert readback.state == "pending" and readback.summary.pending == 2
    assert readback.gate is not None and readback.gate.passed is False
    assert readback.gate.rate_percent == 0 and readback.gate.has_negative is True
    assert count(routing_evaluation_database, "platform_agent.routing_evaluation_outbox") == 1
    assert setup.model.seen == []

    with pytest.raises(AgentError, match="routing_evaluation_in_progress"):
        service.request(
            setup.configuration_id,
            request_for(setup, [("另一批", first)], "eval-second"),
            subject=owner,
            trace_id=uuid4(),
        )
    path = f"/v1/agent-runtime-configurations/{setup.configuration_id}/routing-evaluations"
    body = request_for(setup, [("http 查询", first)], "eval-http").model_dump(mode="json")
    status, rejected = access_request(setup.app, "POST", path, body, headers=bearer("reader-token"))  # type: ignore[arg-type]
    assert status == 409 and isinstance(rejected, dict)
    assert rejected["code"] == "routing_evaluation_in_progress"
    created = {"id": str(run.id)}
    read_path = "/v1/routing-evaluations/" + str(created["id"])
    status, read = access_request(setup.app, "GET", read_path, headers=bearer("reader-token"))  # type: ignore[arg-type]
    assert status == 200 and isinstance(read, dict) and read["state"] == "pending"
    status, listed = access_request(setup.app, "GET", path, headers=bearer("reader-token"))  # type: ignore[arg-type]
    assert status == 200 and isinstance(listed, list) and len(listed) == 1
    assert listed[0]["run"]["id"] == created["id"]
    assert access_request(setup.app, "GET", read_path)[0] == 401  # type: ignore[arg-type]
    assert access_request(setup.app, "GET", read_path, headers=bearer("admin-token"))[0] == 403  # type: ignore[arg-type]
    other = entry_authority.assembly.source.other
    with pytest.raises(AccessDeniedError):
        service.read(run.id, subject=other, trace_id=uuid4())


def test_worker_records_pass_fail_error_resumes_and_never_invokes_capabilities(
    routing_evaluation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    setup = build(routing_evaluation_database, entry_authority)
    owner = entry_authority.assembly.source.subject
    first = setup.publications[0]
    setup.model.choices = {"我要查": (first,), "写诗": (first,)}
    cases: list[tuple[str, UUID | None]] = [
        ("我要查", first),
        ("没人懂", first),
        ("天气", None),
        ("写诗", None),
        ("boom", first),
    ]
    run = setup.services.routing_evaluations.request(
        setup.configuration_id,
        request_for(setup, cases, "eval-worker"),
        subject=owner,
        trace_id=uuid4(),
    )
    worker = AgentRoutingEvaluationWorker(
        setup.services.routing_evaluations, setup.services.invocations.routing
    )

    worker._case(run, 0)  # noqa: SLF001 -- simulate a crash after the first recorded case
    assert setup.model.seen == ["我要查"]
    results = worker.run(run.id)

    assert setup.model.seen == ["我要查", "没人懂", "天气", "写诗", "boom"]
    assert [item.verdict for item in results] == ["passed", "failed", "passed", "failed", "error"]
    assert results[4].error_code == "routing_failed" and results[4].response_id is None
    assert "secret" not in results[4].model_dump_json()
    assert results[0].outcome == "single_match" and results[0].selected_publication_ids == (first,)
    assert results[1].outcome == "no_match" and results[1].selected_publication_ids == ()
    assert worker.run(run.id) == results
    assert len(setup.model.seen) == 5
    readback = setup.services.routing_evaluations.read(run.id, subject=owner, trace_id=uuid4())
    assert readback.state == "completed"
    assert (readback.summary.passed, readback.summary.failed, readback.summary.error) == (2, 2, 1)
    presented = set(setup.publications)
    assert [item.category for item in readback.results] == [
        "passed",
        "not_recognized",
        "passed",
        "negative_matched",
        "error",
    ]
    assert all(set(item.presented_publication_ids) == presented for item in readback.results[:4])
    assert "secret" not in readback.model_dump_json()
    assert (readback.summary.negatives.total, readback.summary.negatives.passed) == (2, 1)
    assert readback.gate is not None and readback.gate.passed is False
    assert readback.gate.rate_percent == 40 and readback.gate.has_negative is True
    listed = setup.services.routing_evaluations.list(
        run.configuration_id, subject=owner, trace_id=uuid4(), limit=5, offset=0
    )
    assert listed[0].gate == readback.gate
    assert count(routing_evaluation_database, "platform_agent.invocations") == 0
    assert count(routing_evaluation_database, "platform_agent.runtime_test_claims") == 0
    with psycopg.connect(routing_evaluation_database) as connection:
        events = connection.execute(
            "SELECT operation,count(*) FROM platform_agent.routing_evaluation_outbox GROUP BY 1"
        ).fetchall()
    assert dict(events) == {
        "runtime.routing_evaluation_requested": 1,
        "runtime.routing_evaluation_case_recorded": 5,
        "runtime.routing_evaluation_completed": 1,
    }


def _forge(run: object, **changes: object) -> AgentRoutingEvaluationResult:
    base = AgentRoutingEvaluationResult(
        id=uuid4(),
        run_id=run.id,
        run_hash=run.integrity_hash,
        case_index=0,  # type: ignore[attr-defined]
        verdict="error",
        error_code="routing_failed",
        actor_id=run.actor_id,  # type: ignore[attr-defined]
        trace_id=run.trace_id,
        created_at=datetime.now(UTC),
        integrity_hash="0" * 64,  # type: ignore[attr-defined]
    ).model_copy(update=changes)
    return base.model_copy(update={"integrity_hash": snapshot_hash(base.model_dump(mode="json"))})


def test_database_guards_reject_foreign_actor_bad_index_and_mutation(
    routing_evaluation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    setup = build(routing_evaluation_database, entry_authority)
    owner = entry_authority.assembly.source.subject
    first = setup.publications[0]
    run = setup.services.routing_evaluations.request(
        setup.configuration_id,
        request_for(setup, [("a", first), ("b", None)], "eval-guard"),
        subject=owner,
        trace_id=uuid4(),
    )
    repository = setup.services.routing_evaluations.repository
    with repository.transaction(), pytest.raises(psycopg.Error):
        repository.add_result(_forge(run, actor_id=entry_authority.assembly.source.other.id))
    with repository.transaction(), pytest.raises(psycopg.Error):
        repository.add_result(_forge(run, case_index=2))
    with repository.transaction(), pytest.raises(psycopg.Error):
        repository.add_result(_forge(run, run_hash="1" * 64))
    with repository.transaction(), pytest.raises(psycopg.Error):
        repository.add_result(_forge(run, conversation_id=uuid4(), turn_id=uuid4()))
    with repository.transaction():
        repository.add_result(_forge(run))
    with repository.transaction(), pytest.raises(psycopg.Error):
        repository.add_result(_forge(run))
    with psycopg.connect(routing_evaluation_database) as connection:
        for sql in (
            "UPDATE platform_agent.routing_evaluation_results SET verdict='failed'",
            "DELETE FROM platform_agent.routing_evaluation_results",
            "UPDATE platform_agent.routing_evaluation_runs SET key='x'",
            "DELETE FROM platform_agent.routing_evaluation_runs",
            "DELETE FROM platform_agent.routing_evaluation_outbox",
            "TRUNCATE platform_agent.routing_evaluation_results",
        ):
            with pytest.raises(psycopg.Error):
                connection.execute(sql)
            connection.rollback()


def test_a_new_run_is_allowed_after_the_previous_one_completed_and_replay_never_blocks(
    routing_evaluation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    setup = build(routing_evaluation_database, entry_authority)
    owner = entry_authority.assembly.source.subject
    service = setup.services.routing_evaluations
    first = setup.publications[0]
    setup.model.choices = {"一": (first,)}
    request = request_for(setup, [("一", first)], "eval-a")
    run = service.request(setup.configuration_id, request, subject=owner, trace_id=uuid4())
    with pytest.raises(AgentError, match="routing_evaluation_in_progress"):
        service.request(
            setup.configuration_id,
            request_for(setup, [("二", first)], "eval-b"),
            subject=owner,
            trace_id=uuid4(),
        )
    assert service.admit(run.id) == run
    assert service.request(setup.configuration_id, request, subject=owner, trace_id=uuid4()) == run
    AgentRoutingEvaluationWorker(service, setup.services.invocations.routing).run(run.id)
    assert not service.repository.has_incomplete(setup.configuration_id, owner.id)
    second = service.request(
        setup.configuration_id,
        request_for(setup, [("二", first)], "eval-b"),
        subject=owner,
        trace_id=uuid4(),
    )
    assert second.id != run.id


def test_a_retest_with_repeated_utterances_is_admitted_by_the_worker_and_completes(
    routing_evaluation_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    """The worker replays a retest as a retest: before, it was replayed as an ordinary set and
    refused (repeated utterances), leaving the run incomplete and blocking the next run."""
    setup = build(routing_evaluation_database, entry_authority)
    owner = entry_authority.assembly.source.subject
    service = setup.services.routing_evaluations
    first = setup.publications[0]
    worker = AgentRoutingEvaluationWorker(service, setup.services.invocations.routing)
    source = service.request(
        setup.configuration_id,
        request_for(setup, [("没人懂", first), ("天气", None)], "eval-source"),
        subject=owner,
        trace_id=uuid4(),
    )
    worker.run(source.id)
    retest = AgentRoutingEvaluationRequest(
        expected_configuration_revision=setup.revision, channel="web", idempotency_key="retest-a",
        cases=tuple(
            AgentRoutingEvaluationCase(
                utterance="没人懂", expected_publication_id=first, source_case_index=0
            )
            for _ in range(2)
        ),
        purpose="retest", retest_of=source.id,
    )  # fmt: skip
    run = service.request(setup.configuration_id, retest, subject=owner, trace_id=uuid4())
    assert service.admit(run.id) == run
    results = worker.run(run.id)
    assert [item.case_index for item in results] == [0, 1]
    assert all(item.error_code != "routing_evaluation_duplicate_utterance" for item in results)
    assert not service.repository.has_incomplete(setup.configuration_id, owner.id)
