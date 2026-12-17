from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from psycopg.types.json import Jsonb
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
from test_routing_evaluation_postgres import (
    ScriptedIntentModel,
    count,
    request_for,
)
from test_routing_evaluation_postgres import (
    routing_evaluation_database as routing_evaluation_database,
)
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.entry_domain import AgentEntryPolicy, HumanEntrySelector
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.failure_diagnosis_domain import (
    AgentFailureDiagnosis,
    AgentFailureDiagnosisRequest,
    FailureDiagnosisModel,
    FailureDiagnosisOutput,
    OutputCase,
    PreparationEntry,
)
from agent_platform_api.agent.failure_diagnosis_worker import AgentFailureDiagnosisWorker
from agent_platform_api.agent.model_policy import AgentTestModelBinding, AgentTestModelPolicies
from agent_platform_api.agent.routing_evaluation_worker import AgentRoutingEvaluationWorker
from agent_platform_api.agent.runtime_composition import (
    build_agent_runtime_services,
)
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.main import create_app
from agent_platform_api.persistence.migrations import MIGRATION_ROOT

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP = (MIGRATION_ROOT / "0087_agent_failure_diagnosis.up.sql").read_text(encoding="utf-8")
TABLES_UP = UP[: UP.index("ALTER TABLE platform_provider_execution.claim")]
DOWN = (MIGRATION_ROOT / "0087_agent_failure_diagnosis.down.sql").read_text(encoding="utf-8")
TABLES_DOWN = DOWN[DOWN.index("DROP TABLE IF EXISTS platform_agent.failure_diagnosis_outbox") :]


@pytest.fixture
def diagnosis_database(routing_evaluation_database: str) -> Iterator[str]:
    with psycopg.connect(routing_evaluation_database) as connection:
        connection.execute(TABLES_UP)
    try:
        yield routing_evaluation_database
    finally:
        with psycopg.connect(routing_evaluation_database) as connection:
            connection.execute(TABLES_DOWN)


class FakeModels:
    def __init__(self, model: FailureDiagnosisModel | None) -> None:
        self.model = model

    def current(self) -> FailureDiagnosisModel | None:
        return self.model


class FakeGenerator:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.output: FailureDiagnosisOutput | Exception | None = None

    def generate(self, diagnosis: object, prompt: dict[str, object]) -> FailureDiagnosisOutput:
        self.calls.append(prompt)
        if isinstance(self.output, Exception):
            raise self.output
        assert self.output is not None
        return self.output


def model() -> FailureDiagnosisModel:
    return FailureDiagnosisModel(
        registry_id=uuid4(), approval_reference="model-usage-approval/x@1", approved_by=uuid4()
    )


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
    intent = ScriptedIntentModel()
    services = build_agent_runtime_services(
        dsn,
        source.services,
        scenario.administration,
        AgentTestModelPolicies((AgentTestModelBinding(policy, "diagnosis-adapter", "1", intent),)),
        failure_diagnosis_models=models,
        failure_diagnosis_generator=generator,
    )
    authority = source.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        ),
        agent_runtime_services=services,
    )
    return configured, services, intent, app


def completed_run(services, intent, scenario, configured, verdicts):  # type: ignore[no-untyped-def]
    """A finished evaluation: (utterance, expected, chosen); 'boom' makes the case an error."""
    owner = scenario.assembly.source.subject
    publications = scenario.assembly.frozen.configuration.publication_ids
    cases = []
    for utterance, expected, chosen in verdicts:
        cases.append((utterance, publications[0] if expected else None))
        intent.choices[utterance] = (publications[0],) if chosen else ()
    holder = SimpleNamespace(publications=publications, revision=configured.revision)
    run = services.routing_evaluations.request(
        configured.id,
        request_for(holder, cases, "eval-" + str(uuid4())),  # type: ignore[arg-type]
        subject=owner,
        trace_id=uuid4(),
    )
    AgentRoutingEvaluationWorker(services.routing_evaluations, services.invocations.routing).run(
        run.id
    )
    return run


def ask(key: str, *entries: tuple[int, str]) -> AgentFailureDiagnosisRequest:
    return AgentFailureDiagnosisRequest(
        idempotency_key=key,
        preparation=tuple(PreparationEntry(case_index=i, code=c) for i, c in entries),
    )


def instruction_output(index: int = 1) -> FailureDiagnosisOutput:
    return FailureDiagnosisOutput(
        cases=(OutputCase(case_index=index, klass="instruction", reason="缺少业务背景"),),
        corpus_fixes=(),
        instruction="新的说明",
        capability_fixes=(),
        flow_request=None,
    )


def test_request_validation_environment_only_no_call_idempotency_and_authorization(
    diagnosis_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, intent, app = build(
        diagnosis_database, entry_authority, models, generator
    )
    owner = entry_authority.assembly.source.subject
    other = entry_authority.assembly.source.other
    diagnoses = services.failure_diagnoses
    holder = SimpleNamespace(
        publications=entry_authority.assembly.frozen.configuration.publication_ids,
        revision=configured.revision,
    )
    good = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [("全部通过", True, True), ("天气", False, False)],
    )
    with pytest.raises(AgentError, match="failure_diagnosis_nothing_to_diagnose"):
        diagnoses.request(good.id, ask("d0"), subject=owner, trace_id=uuid4())

    environment = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [("我要查", True, True), ("boom", True, False)],
    )
    request = ask("d-env", (1, "environment"))
    result_before = count(diagnosis_database, "platform_agent.failure_diagnosis_results")
    models.model = None
    stored = diagnoses.request(environment.id, request, subject=owner, trace_id=uuid4())
    assert stored.model is None and stored.environment_cases == (1,) and stored.to_classify == ()
    assert generator.calls == []
    readback = diagnoses.read(stored.id, subject=owner, trace_id=uuid4())
    assert readback.state == "completed" and readback.result is not None
    assert [(c.case_index, c.klass) for c in readback.result.cases] == [(1, "environment")]
    assert readback.result.instruction is None and readback.result.flow_request is None
    assert (
        count(diagnosis_database, "platform_agent.failure_diagnosis_results") == result_before + 1
    )
    assert diagnoses.request(environment.id, request, subject=owner, trace_id=uuid4()) == stored
    with pytest.raises(AgentError, match="failure_diagnosis_idempotency_conflict"):
        diagnoses.request(
            environment.id, ask("d-env", (1, "prepared")), subject=owner, trace_id=uuid4()
        )
    models.model = model()

    failing = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [
            ("我要查", True, True),
            ("没人懂", True, False),
            ("写诗", False, True),
            ("boom", True, False),
        ],
    )
    pending = services.routing_evaluations.request(
        configured.id,
        request_for(holder, [("还没跑", holder.publications[0])], "eval-pending"),  # type: ignore[arg-type]
        subject=owner,
        trace_id=uuid4(),
    )
    with pytest.raises(AgentError, match="failure_diagnosis_run_incomplete"):
        diagnoses.request(pending.id, ask("d1"), subject=owner, trace_id=uuid4())
    with pytest.raises(AgentError, match="failure_diagnosis_preparation_invalid"):
        diagnoses.request(failing.id, ask("d1", (40, "prepared")), subject=owner, trace_id=uuid4())
    with pytest.raises(AgentError, match="failure_diagnosis_preparation_invalid"):
        diagnoses.request(
            failing.id,
            ask("d1", (1, "prepared"), (1, "environment")),
            subject=owner,
            trace_id=uuid4(),
        )
    with pytest.raises(AccessDeniedError):
        diagnoses.request(failing.id, ask("d1"), subject=other, trace_id=uuid4())
    models.model = None
    with pytest.raises(AgentError, match="failure_diagnosis_model_unavailable"):
        diagnoses.request(failing.id, ask("d1"), subject=owner, trace_id=uuid4())
    models.model = model()
    first = diagnoses.request(
        failing.id, ask("d1", (3, "environment")), subject=owner, trace_id=uuid4()
    )
    assert first.to_classify == (1, 2) and first.environment_cases == (3,)
    assert first.run_id == failing.id and first.model == models.model
    assert first.current_instruction == entry_authority.assembly.frozen.configuration.instruction
    with pytest.raises(AgentError, match="failure_diagnosis_in_progress"):
        diagnoses.request(failing.id, ask("d2"), subject=owner, trace_id=uuid4())
    assert generator.calls == []
    with pytest.raises(AccessDeniedError):
        diagnoses.read(first.id, subject=other, trace_id=uuid4())

    path = f"/v1/routing-evaluations/{failing.id}/diagnoses"
    body = {"idempotency_key": "d-http", "preparation": [{"case_index": 1, "code": "environment"}]}
    status, rejected = access_request(app, "POST", path, body, headers=bearer("reader-token"))  # type: ignore[arg-type]
    assert status == 409 and isinstance(rejected, dict)
    assert rejected["code"] == "failure_diagnosis_in_progress"
    read_path = "/v1/failure-diagnoses/" + str(first.id)
    status, read = access_request(app, "GET", read_path, headers=bearer("reader-token"))  # type: ignore[arg-type]
    assert status == 200 and isinstance(read, dict) and read["state"] == "pending"
    status, listed = access_request(app, "GET", path, headers=bearer("reader-token"))  # type: ignore[arg-type]
    assert status == 200 and isinstance(listed, list) and len(listed) == 1
    assert access_request(app, "GET", read_path)[0] == 401  # type: ignore[arg-type]
    assert access_request(app, "GET", read_path, headers=bearer("admin-token"))[0] == 403  # type: ignore[arg-type]
    assert access_request(app, "POST", path, body, headers=bearer("admin-token"))[0] == 403  # type: ignore[arg-type]
    bad = {"idempotency_key": "d-bad", "preparation": [{"case_index": 0, "code": "nonsense"}]}
    assert access_request(app, "POST", path, bad, headers=bearer("reader-token"))[0] == 422  # type: ignore[arg-type]


def test_worker_makes_one_call_stores_platform_classes_and_never_provider_text(
    diagnosis_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, intent, app = build(
        diagnosis_database, entry_authority, models, generator
    )
    owner = entry_authority.assembly.source.subject
    failing = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [("我要查", True, True), ("没人懂", True, False), ("boom", True, False)],
    )
    diagnoses = services.failure_diagnoses
    diagnosis = diagnoses.request(
        failing.id, ask("w1", (2, "environment")), subject=owner, trace_id=uuid4()
    )
    worker = AgentFailureDiagnosisWorker(diagnoses)
    generator.output = instruction_output(1)
    result = worker.run(diagnosis.id)
    assert result.error_code is None and result.instruction == "新的说明"
    assert [(c.case_index, c.klass) for c in result.cases] == [
        (1, "instruction"),
        (2, "environment"),
    ]
    assert worker.run(diagnosis.id) == result and len(generator.calls) == 1
    prompt = generator.calls[0]
    assert prompt["schema"] == "routing-failure-diagnosis-prompt/2"
    classify = prompt["cases_to_classify"]
    assert isinstance(classify, list) and [item["case_index"] for item in classify] == [1]
    assert classify[0]["category"] == "not_recognized" and classify[0]["preparation"] == "none"
    assert prompt["platform_flow_cases"] == []
    assert [item["utterance"] for item in prompt["passed_cases"]] == ["我要查"]  # type: ignore[attr-defined]
    steps = prompt["workflow_steps"]
    assert isinstance(steps, list) and all(
        set(item) == {"name", "kind", "handling_role", "actions"} for item in steps
    )
    assert all(
        set(item) == {"publication_id", "name", "kind", "description", "step", "action"}
        for item in prompt["capabilities"]  # type: ignore[attr-defined]
    )
    assert diagnoses.read(diagnosis.id, subject=owner, trace_id=uuid4()).state == "completed"
    assert count(diagnosis_database, "platform_agent.failure_diagnosis_outbox") == 2
    path = f"/v1/failure-diagnoses/{diagnosis.id}"
    status, read = access_request(app, "GET", path, headers=bearer("reader-token"))  # type: ignore[arg-type]
    assert status == 200 and isinstance(read, dict)
    assert {c["class"] for c in read["result"]["cases"]} == {"instruction", "environment"}

    for key, output, code in (
        (
            "w2",
            FailureDiagnosisOutput(
                cases=(), corpus_fixes=(), instruction=None, capability_fixes=(), flow_request=None
            ),
            "failure_diagnosis_output_invalid:coverage",
        ),
        ("w3", RuntimeError("secret provider text"), "failure_diagnosis_failed"),
    ):
        again = diagnoses.request(
            failing.id, ask(key, (2, "environment")), subject=owner, trace_id=uuid4()
        )
        generator.output = output
        outcome = worker.run(again.id)
        assert outcome.error_code == code and outcome.cases == ()
        assert "secret" not in outcome.model_dump_json()
    assert len(generator.calls) == 3


def test_database_guards_are_immutable_and_reject_forged_sources(
    diagnosis_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, intent, _ = build(diagnosis_database, entry_authority, models, generator)
    owner = entry_authority.assembly.source.subject
    failing = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [("我要查", True, True), ("没人懂", True, False)],
    )
    diagnoses = services.failure_diagnoses
    diagnosis = diagnoses.request(failing.id, ask("g1"), subject=owner, trace_id=uuid4())
    generator.output = instruction_output(1)
    AgentFailureDiagnosisWorker(diagnoses).run(diagnosis.id)
    with psycopg.connect(diagnosis_database) as connection:
        for table in ("failure_diagnoses", "failure_diagnosis_results", "failure_diagnosis_outbox"):
            with pytest.raises(psycopg.Error):
                connection.execute(f"DELETE FROM platform_agent.{table}")  # noqa: S608
            connection.rollback()
            with pytest.raises(psycopg.Error):
                connection.execute(f"UPDATE platform_agent.{table} SET trace_id=trace_id")  # noqa: S608
            connection.rollback()

    def rehash(value):  # type: ignore[no-untyped-def]
        return value.model_copy(
            update={"integrity_hash": snapshot_hash(value.model_dump(mode="json"))}
        )

    forged = rehash(
        diagnosis.model_copy(
            update={
                "id": uuid4(),
                "idempotency_key": "f",
                "current_instruction": "伪造",
                "integrity_hash": "0" * 64,
            }
        )
    )
    with pytest.raises(psycopg.Error):
        diagnoses.repository.add_diagnosis(forged)
    stranger = rehash(
        diagnosis.model_copy(
            update={
                "id": uuid4(),
                "idempotency_key": "o",
                "actor_id": entry_authority.assembly.source.other.id,
                "integrity_hash": "0" * 64,
            }
        )
    )
    with pytest.raises(psycopg.Error):
        diagnoses.repository.add_diagnosis(stranger)
    no_model = rehash(
        diagnosis.model_copy(
            update={
                "id": uuid4(),
                "idempotency_key": "n",
                "model": None,
                "integrity_hash": "0" * 64,
            }
        )
    )
    with pytest.raises(psycopg.Error):
        diagnoses.repository.add_diagnosis(no_model)
    holder = SimpleNamespace(
        publications=entry_authority.assembly.frozen.configuration.publication_ids,
        revision=configured.revision,
    )
    open_run = services.routing_evaluations.request(
        configured.id,
        request_for(holder, [("未完成", holder.publications[0])], "e-open"),  # type: ignore[arg-type]
        subject=owner,
        trace_id=uuid4(),
    )
    early = rehash(
        diagnosis.model_copy(
            update={
                "id": uuid4(),
                "run_id": open_run.id,
                "run_hash": open_run.integrity_hash,
                "idempotency_key": "e",
                "integrity_hash": "0" * 64,
            }
        )
    )
    with pytest.raises(psycopg.Error):
        diagnoses.repository.add_diagnosis(early)


def test_tables_migrate_down_and_up_again_when_empty(diagnosis_database: str) -> None:
    with psycopg.connect(diagnosis_database) as connection:
        connection.execute(TABLES_DOWN)
    with psycopg.connect(diagnosis_database) as connection:
        connection.execute(TABLES_UP)
    assert count(diagnosis_database, "platform_agent.failure_diagnoses") == 0


UP_0143 = (MIGRATION_ROOT / "0143_failure_diagnosis_data_qa_only.up.sql").read_text(
    encoding="utf-8"
)
DOWN_0143 = (MIGRATION_ROOT / "0143_failure_diagnosis_data_qa_only.down.sql").read_text(
    encoding="utf-8"
)


def data_qa_only_diagnosis() -> AgentFailureDiagnosis:
    from agent_platform_api.agent.failure_diagnosis_domain import AgentFailureDiagnosis

    draft = AgentFailureDiagnosis(
        id=uuid4(),
        run_id=uuid4(),
        run_hash="a" * 64,
        configuration_id=uuid4(),
        agent_id=uuid4(),
        agent_version_id=uuid4(),
        agent_hash="b" * 64,
        capabilities=(),  # a 问数-only agent assembles no business capability
        current_instruction="只回答设备问数",
        idempotency_key="data-qa-only",
        actor_id=uuid4(),
        trace_id=uuid4(),
        created_at=datetime.now(UTC),
        integrity_hash="0" * 64,
    )
    return draft.model_copy(update={"integrity_hash": snapshot_hash(draft.model_dump(mode="json"))})


def insert_without_source_triggers(
    connection: psycopg.Connection, value: AgentFailureDiagnosis
) -> None:
    """Triggers and foreign keys off (replica role): only the table CHECK is under test."""
    connection.execute("SET session_replication_role = replica")
    connection.execute(
        "INSERT INTO platform_agent.failure_diagnoses (id,run_id,run_hash,configuration_id,"
        "agent_id,agent_version_id,agent_hash,actor_id,trace_id,key,created_at,"
        "integrity_hash,payload) "
        "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            value.id, value.run_id, value.run_hash, value.configuration_id, value.agent_id,
            value.agent_version_id, value.agent_hash, value.actor_id, value.trace_id,
            value.idempotency_key, value.created_at, value.integrity_hash,
            Jsonb(value.model_dump(mode="json")),
        ),
    )  # fmt: skip


def test_a_diagnosis_of_a_data_qa_only_agent_needs_migration_0143(diagnosis_database: str) -> None:
    from agent_platform_api.persistence.agent_failure_diagnosis_repository import (
        PostgresAgentFailureDiagnosisRepository,
    )

    value = data_qa_only_diagnosis()
    with psycopg.connect(diagnosis_database) as connection:
        with pytest.raises(psycopg.errors.CheckViolation):  # 0087 requires >= 1 capability
            insert_without_source_triggers(connection, value)
        connection.rollback()
        connection.execute(UP_0143)
        connection.commit()
        insert_without_source_triggers(connection, value)
        connection.commit()
        definition = connection.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint "
            "WHERE conname='failure_diagnoses_check'"
        ).fetchone()
    assert definition is not None and "capabilities'::text)) >= 0)" in definition[0]
    assert "capabilities'::text)) >= 1)" not in definition[0] and "<= 100)" in definition[0]
    repository = PostgresAgentFailureDiagnosisRepository(diagnosis_database)
    stored = repository.diagnosis(value.id)  # reads back and verifies the integrity hash
    assert stored == value and stored.capabilities == ()
    with psycopg.connect(diagnosis_database) as connection:
        with pytest.raises(psycopg.Error, match="without capabilities"):
            connection.execute(DOWN_0143)  # append-only evidence blocks the rollback
        connection.rollback()


def test_a_diagnosis_of_the_stable_failures_is_admitted_by_the_worker(
    diagnosis_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    """Requested with the stable case indexes (the others were unstable on retest): the worker
    replays it with those indexes instead of refusing it as an idempotency conflict."""
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, intent, _app = build(
        diagnosis_database, entry_authority, models, generator
    )
    owner = entry_authority.assembly.source.subject
    failing = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [("我要查", True, True), ("没人懂", True, False), ("boom", True, False)],
    )
    diagnoses = services.failure_diagnoses
    request = ask("stable-1", (2, "environment")).model_copy(update={"case_indexes": (1,)})
    diagnosis = diagnoses.request(failing.id, request, subject=owner, trace_id=uuid4())
    assert diagnosis.unstable_case_indexes == (2,)
    assert diagnoses.admit(diagnosis.id) == diagnosis
    generator.output = instruction_output(1)
    result = AgentFailureDiagnosisWorker(diagnoses).run(diagnosis.id)
    assert result.error_code is None and [c.case_index for c in result.cases] == [1]


def test_the_run_after_a_repair_records_what_it_checks_and_can_be_traced_back_for_undo(
    diagnosis_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    """The rerun after a one-click repair carries its lineage (diagnosis, base run, base agent
    version); a run recorded before lineage is traced back to the latest completed diagnosis."""
    from agent_platform_api.agent.routing_evaluation_domain import (
        AgentRoutingEvaluationCase,
        AgentRoutingEvaluationRequest,
        RepairLineage,
    )

    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, intent, _app = build(
        diagnosis_database, entry_authority, models, generator
    )
    owner = entry_authority.assembly.source.subject
    base = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [("我要查", True, True), ("没人懂", True, False)],
    )
    diagnoses = services.failure_diagnoses
    diagnosis = diagnoses.request(base.id, ask("lineage-1"), subject=owner, trace_id=uuid4())
    generator.output = instruction_output(1)
    AgentFailureDiagnosisWorker(diagnoses).run(diagnosis.id)
    evaluations = services.routing_evaluations
    assert evaluations.repository.inferred_repair(base) is None  # the first version has no repair
    with pytest.raises(AgentError, match="repair_source_not_found"):
        evaluations.repair_source(base.id, subject=owner, trace_id=uuid4())

    assembly, frozen = entry_authority.assembly.service, entry_authority.assembly.frozen
    draft = assembly.get(frozen.agent_id, subject=owner, trace_id=uuid4())
    saved = assembly.update(
        frozen.agent_id,
        draft.revision,
        draft.configuration.model_copy(update={"instruction": "新的说明"}),
        subject=owner,
        trace_id=uuid4(),
    )
    repaired = assembly.freeze(frozen.agent_id, saved.revision, subject=owner, trace_id=uuid4())
    second = entry_authority.administration.configure(
        frozen.agent_id, repaired.id, 0, configured.policy, subject=owner, trace_id=uuid4()
    )
    lineage = RepairLineage(
        diagnosis_id=diagnosis.id, base_run_id=base.id, base_agent_version_id=frozen.id
    )
    publication = frozen.configuration.publication_ids[0]

    def rerun(key: str, repair: RepairLineage | None) -> AgentRoutingEvaluationRequest:
        return AgentRoutingEvaluationRequest(
            expected_configuration_revision=second.revision, channel="web", idempotency_key=key,
            cases=(
                AgentRoutingEvaluationCase(utterance="我要查", expected_publication_id=publication),
            ),
            repair=repair,
        )  # fmt: skip

    # a run recorded without lineage, the first on the repaired version: traced to the diagnosis
    legacy = evaluations.request(second.id, rerun("legacy", None), subject=owner, trace_id=uuid4())
    assert evaluations.repository.inferred_repair(legacy) == (diagnosis.id, base.id, frozen.id)
    inferred = evaluations.repair_source(legacy.id, subject=owner, trace_id=uuid4())
    assert (inferred.base_agent_version_id, inferred.inferred) == (frozen.id, True)
    worker = AgentRoutingEvaluationWorker(evaluations, services.invocations.routing)
    worker.run(legacy.id)
    with pytest.raises(AgentError, match="routing_repair_lineage_invalid"):
        evaluations.request(
            second.id,
            rerun("bad", lineage.model_copy(update={"diagnosis_id": uuid4()})),
            subject=owner,
            trace_id=uuid4(),
        )
    checked = evaluations.request(second.id, rerun("ok", lineage), subject=owner, trace_id=uuid4())
    assert checked.repair == lineage and evaluations.admit(checked.id) == checked
    source = evaluations.repair_source(checked.id, subject=owner, trace_id=uuid4())
    assert (source.diagnosis_id, source.base_agent_version_id, source.inferred) == (
        diagnosis.id,
        frozen.id,
        False,
    )
    worker.run(checked.id)
    later = evaluations.request(second.id, rerun("later", None), subject=owner, trace_id=uuid4())
    assert evaluations.repository.inferred_repair(later) is None  # no longer the first run
