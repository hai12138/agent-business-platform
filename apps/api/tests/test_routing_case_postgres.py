from collections.abc import Iterator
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
from test_agent_model_policy import RecordingTestModel
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_conversation_routing import routing_database as routing_database
from test_conversation_service import conversation_database as conversation_database
from test_conversation_turns import turn_database as turn_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.routing_case_domain import (
    AgentRoutingCaseGeneration,
    AgentRoutingCaseGenerationRequest,
    AgentRoutingCaseGenerationResult,
    RoutingCaseModel,
    RoutingCaseOutput,
    RoutingCaseOutputPositive,
)
from agent_platform_api.agent.routing_case_worker import AgentRoutingCaseGenerationWorker
from agent_platform_api.agent.runtime_composition import (
    build_agent_runtime_services,
)
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.main import create_app
from agent_platform_api.persistence.agent_runtime_evidence_migrations import (
    AgentRuntimeEvidenceMigrationRunner,
)
from agent_platform_api.persistence.migrations import MIGRATION_ROOT

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP = (MIGRATION_ROOT / "0084_agent_routing_case_generation.up.sql").read_text(encoding="utf-8")
TABLES_UP = UP[: UP.index("ALTER TABLE platform_provider_execution.claim")]
DOWN = (MIGRATION_ROOT / "0084_agent_routing_case_generation.down.sql").read_text(encoding="utf-8")
TABLES_DOWN = DOWN[DOWN.index("DROP TABLE IF EXISTS platform_agent.routing_case_outbox") :]


@pytest.fixture
def routing_case_database(agent_invocation_database: str) -> Iterator[str]:
    evidence = AgentRuntimeEvidenceMigrationRunner(agent_invocation_database)
    evidence.up()
    with psycopg.connect(agent_invocation_database) as connection:
        connection.execute(TABLES_UP)
    try:
        yield agent_invocation_database
    finally:
        with psycopg.connect(agent_invocation_database) as connection:
            connection.execute(TABLES_DOWN)
        evidence.down()


class FakeModels:
    def __init__(self, model: RoutingCaseModel | None) -> None:
        self.model = model

    def current(self) -> RoutingCaseModel | None:
        return self.model


class FakeGenerator:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.output: RoutingCaseOutput | Exception | None = None

    def generate(
        self, generation: AgentRoutingCaseGeneration, prompt: dict[str, object]
    ) -> RoutingCaseOutput:
        self.calls.append(prompt)
        if isinstance(self.output, Exception):
            raise self.output
        assert self.output is not None
        return self.output


def build(dsn: str, scenario: EntryAuthorityScenario, models: FakeModels, generator: FakeGenerator):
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
    services = build_agent_runtime_services(
        dsn,
        source.services,
        scenario.administration,
        AgentTestModelPolicies(
            (AgentTestModelBinding(policy, "case-test-adapter", "1", RecordingTestModel()),)
        ),
        routing_case_models=models,
        routing_case_generator=generator,
    )
    authority = source.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        ),
        agent_runtime_services=services,
    )
    return configured, services, app


def model() -> RoutingCaseModel:
    return RoutingCaseModel(
        registry_id=uuid4(), approval_reference="model-usage-approval/x@1", approved_by=uuid4()
    )


def valid_output(publication: UUID, count: int = 2, negatives: int = 2) -> RoutingCaseOutput:
    return RoutingCaseOutput(
        positives=tuple(
            RoutingCaseOutputPositive(publication_id=publication, utterance=f"  我要办理第{i}件事 ")
            for i in range(count)
        ),
        negatives=tuple(f"今天天气怎么样{i}" for i in range(negatives)),
    )


def request(configured_revision: int, key: str, positives: int = 2, negatives: int = 2):
    return AgentRoutingCaseGenerationRequest(
        expected_configuration_revision=configured_revision,
        channel="web",
        positives_per_capability=positives,
        negative_count=negatives,
        idempotency_key=key,
    )


def test_request_admission_counts_model_idempotency_and_owner_only_read(
    routing_case_database: str,
    entry_authority: EntryAuthorityScenario,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, app = build(routing_case_database, entry_authority, models, generator)
    owner = entry_authority.assembly.source.subject
    service = services.routing_case_generations
    capabilities = len(entry_authority.assembly.frozen.capabilities)

    run = service.request(
        configured.id, request(configured.revision, "gen-1"), subject=owner, trace_id=uuid4()
    )
    assert run.actor_id == owner.id and run.model == models.model
    assert run.capabilities == entry_authority.assembly.frozen.capabilities
    again = service.request(
        configured.id, request(configured.revision, "gen-1"), subject=owner, trace_id=uuid4()
    )
    assert again == run
    with pytest.raises(AgentError, match="routing_case_generation_idempotency_conflict"):
        service.request(
            configured.id,
            request(configured.revision, "gen-1", positives=3),
            subject=owner,
            trace_id=uuid4(),
        )
    models.model = None
    assert (
        service.request(
            configured.id, request(configured.revision, "gen-1"), subject=owner, trace_id=uuid4()
        )
        == run
    )
    with pytest.raises(AgentError, match="routing_case_generation_model_unavailable"):
        service.request(
            configured.id, request(configured.revision, "gen-2"), subject=owner, trace_id=uuid4()
        )
    models.model = model()
    monkeypatch.setattr(
        "agent_platform_api.agent.routing_case_generation.MAX_GENERATED_CASES", capabilities * 2
    )
    with pytest.raises(AgentError, match="routing_case_generation_count_invalid"):
        service.request(
            configured.id,
            request(configured.revision, "gen-3", positives=2, negatives=1),
            subject=owner,
            trace_id=uuid4(),
        )
    monkeypatch.undo()
    stale = request(configured.revision + 1, "gen-4")
    with pytest.raises(AgentError, match="agent_runtime_revision_conflict"):
        service.request(configured.id, stale, subject=owner, trace_id=uuid4())

    path = f"/v1/agent-runtime-configurations/{configured.id}/routing-case-generations"
    body = request(configured.revision, "gen-http").model_dump(mode="json")
    with pytest.raises(AgentError, match="routing_case_generation_in_progress"):
        service.request(
            configured.id, request(configured.revision, "gen-5"), subject=owner, trace_id=uuid4()
        )
    status, rejected = access_request(app, "POST", path, body, headers=bearer("reader-token"))
    assert status == 409 and isinstance(rejected, dict)
    assert rejected["code"] == "routing_case_generation_in_progress"
    created = {"id": str(run.id)}
    read_path = "/v1/routing-case-generations/" + str(created["id"])
    status, read = access_request(app, "GET", read_path, headers=bearer("reader-token"))
    assert status == 200 and isinstance(read, dict) and read["state"] == "pending"
    status, listed = access_request(app, "GET", path, headers=bearer("reader-token"))
    assert status == 200 and isinstance(listed, list) and len(listed) == 1
    assert access_request(app, "GET", read_path)[0] == 401
    assert access_request(app, "GET", read_path, headers=bearer("admin-token"))[0] == 403
    with pytest.raises(AccessDeniedError):
        service.read(run.id, subject=entry_authority.assembly.source.other, trace_id=uuid4())
    assert generator.calls == []


def test_worker_prompt_validation_single_call_and_stable_failure_codes(
    routing_case_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, _ = build(routing_case_database, entry_authority, models, generator)
    owner = entry_authority.assembly.source.subject
    publication = entry_authority.assembly.frozen.capabilities[0].publication_id
    worker = AgentRoutingCaseGenerationWorker(services.routing_case_generations)
    service = services.routing_case_generations
    per = 2 if len(entry_authority.assembly.frozen.capabilities) == 1 else 1

    def submit(key: str, **kw: int) -> AgentRoutingCaseGeneration:
        return service.request(
            configured.id, request(configured.revision, key, **kw), subject=owner, trace_id=uuid4()
        )

    first = submit("ok", positives=per)
    capabilities = entry_authority.assembly.frozen.capabilities
    generator.output = RoutingCaseOutput(
        positives=tuple(
            RoutingCaseOutputPositive(
                publication_id=c.publication_id, utterance=f" 办理事项{c.capability_id}{i} "
            )
            for c in capabilities
            for i in range(per + 1)
        ),
        negatives=("今天天气怎么样", "帮我写一首诗", "今天天气怎么样"),
    )
    result = worker.run(first.id)
    assert result.error_code is None
    assert len(result.positives) == len(capabilities) * per and len(result.negatives) == 2
    assert all(item.utterance == item.utterance.strip() for item in result.positives)
    assert {item.publication_id for item in result.positives} == {
        c.publication_id for c in capabilities
    }
    assert len(generator.calls) == 1
    assert worker.run(first.id) == result and len(generator.calls) == 1

    prompt = generator.calls[0]
    assert set(prompt) == {
        "schema",
        "task",
        "businesses",
        "capabilities",
        "positives_per_capability",
        "negative_count",
    }
    assert prompt["positives_per_capability"] == per and prompt["negative_count"] == 2
    assert all(
        set(item) == {"publication_id", "name", "kind", "description", "business_name"}
        for item in prompt["capabilities"]  # type: ignore[attr-defined]
    )
    assert all(set(item) == {"name", "description"} for item in prompt["businesses"])  # type: ignore[attr-defined]

    short = submit("short", positives=per)
    generator.output = valid_output(publication, count=0, negatives=2)
    assert worker.run(short.id).error_code == "routing_case_generation_output_invalid:coverage"
    assert len(generator.calls) == 2

    boom = submit("boom", positives=per)
    generator.output = RuntimeError("secret provider text")
    failed = worker.run(boom.id)
    assert failed.error_code == "routing_case_generation_failed"
    assert "secret" not in failed.model_dump_json()
    assert worker.run(boom.id) == failed and len(generator.calls) == 3

    drift = submit("drift", positives=per)
    generator.output = AgentError("routing_case_generation_model_changed")
    assert worker.run(drift.id).error_code == "routing_case_generation_model_changed"
    with psycopg.connect(routing_case_database) as connection:
        events = connection.execute(
            "SELECT operation,count(*) FROM platform_agent.routing_case_outbox GROUP BY 1"
        ).fetchall()
    assert dict(events) == {
        "runtime.routing_case_generation_requested": 4,
        "runtime.routing_case_generation_completed": 4,
    }
    readback = service.read(first.id, subject=owner, trace_id=uuid4())
    assert readback.state == "completed" and readback.result == result


def test_database_guards_reject_foreign_actor_wrong_counts_and_mutation(
    routing_case_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, _ = build(routing_case_database, entry_authority, models, generator)
    owner = entry_authority.assembly.source.subject
    service = services.routing_case_generations
    capabilities = entry_authority.assembly.frozen.capabilities
    generation = service.request(
        configured.id,
        request(configured.revision, "guard", positives=1, negatives=1),
        subject=owner,
        trace_id=uuid4(),
    )
    repository = service.repository

    def forge(**changes: object) -> AgentRoutingCaseGenerationResult:
        base = AgentRoutingCaseGenerationResult.model_validate(
            {
                "id": uuid4(),
                "generation_id": generation.id,
                "generation_hash": generation.integrity_hash,
                "positives": [
                    {"publication_id": str(c.publication_id), "utterance": f"办理事项{i}"}
                    for i, c in enumerate(capabilities)
                ],
                "negatives": ["今天天气怎么样"],
                "error_code": None,
                "actor_id": generation.actor_id,
                "trace_id": generation.trace_id,
                "created_at": datetime.now(UTC),
                "integrity_hash": "0" * 64,
            }
            | changes
        )
        return base.model_copy(
            update={"integrity_hash": snapshot_hash(base.model_dump(mode="json"))}
        )

    for bad in (
        {"actor_id": entry_authority.assembly.source.other.id},
        {"generation_hash": "1" * 64},
        {"negatives": []},
        {
            "positives": [{"publication_id": str(uuid4()), "utterance": "办理事项"}]
            * len(capabilities)
        },
    ):
        with repository.transaction(), pytest.raises((psycopg.Error, AgentError)):
            repository.add_result(forge(**bad))
    with repository.transaction():
        repository.add_result(forge())
    with repository.transaction(), pytest.raises(psycopg.Error):
        repository.add_result(forge())
    with psycopg.connect(routing_case_database) as connection:
        for sql in (
            "UPDATE platform_agent.routing_case_results SET error_code='x'",
            "DELETE FROM platform_agent.routing_case_results",
            "UPDATE platform_agent.routing_case_generations SET key='x'",
            "DELETE FROM platform_agent.routing_case_generations",
            "DELETE FROM platform_agent.routing_case_outbox",
            "TRUNCATE platform_agent.routing_case_results",
        ):
            with pytest.raises(psycopg.Error):
                connection.execute(sql)
            connection.rollback()
