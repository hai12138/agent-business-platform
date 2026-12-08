from collections.abc import Iterator
from types import SimpleNamespace
from uuid import uuid4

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
from agent_platform_api.agent.instruction_repair_domain import (
    AgentInstructionRepairRequest,
    AgentInstructionRepairResult,
    InstructionRepairModel,
    InstructionRepairOutput,
)
from agent_platform_api.agent.instruction_repair_worker import AgentInstructionRepairWorker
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

UP = (MIGRATION_ROOT / "0086_agent_instruction_repair.up.sql").read_text(encoding="utf-8")
TABLES_UP = UP[: UP.index("ALTER TABLE platform_provider_execution.claim")]
DOWN = (MIGRATION_ROOT / "0086_agent_instruction_repair.down.sql").read_text(encoding="utf-8")
TABLES_DOWN = DOWN[DOWN.index("DROP TABLE IF EXISTS platform_agent.instruction_repair_outbox") :]


@pytest.fixture
def repair_database(routing_evaluation_database: str) -> Iterator[str]:
    with psycopg.connect(routing_evaluation_database) as connection:
        connection.execute(TABLES_UP)
    try:
        yield routing_evaluation_database
    finally:
        with psycopg.connect(routing_evaluation_database) as connection:
            connection.execute(TABLES_DOWN)


class FakeModels:
    def __init__(self, model: InstructionRepairModel | None) -> None:
        self.model = model

    def current(self) -> InstructionRepairModel | None:
        return self.model


class FakeGenerator:
    def __init__(self) -> None:
        self.calls: list[dict[str, object]] = []
        self.output: InstructionRepairOutput | Exception | None = None

    def generate(self, repair: object, prompt: dict[str, object]) -> InstructionRepairOutput:
        self.calls.append(prompt)
        if isinstance(self.output, Exception):
            raise self.output
        assert self.output is not None
        return self.output


def model() -> InstructionRepairModel:
    return InstructionRepairModel(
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
        AgentTestModelPolicies((AgentTestModelBinding(policy, "repair-adapter", "1", intent),)),
        instruction_repair_models=models,
        instruction_repair_generator=generator,
    )
    authority = source.services.publications.authority
    app = create_app(
        access_application=AccessApplication(
            authority.repository, authority.directory, SyntheticVerifier(), authority.authorization
        ),
        agent_runtime_services=services,
    )
    return configured, services, intent, app


def completed_run(services, intent, scenario, configured, verdicts):
    """A finished evaluation: (utterance, expected index or None, chosen index or None)."""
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


def test_request_validation_pinning_idempotency_and_authorization(
    repair_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, intent, app = build(repair_database, entry_authority, models, generator)
    owner = entry_authority.assembly.source.subject
    other = entry_authority.assembly.source.other
    repairs = services.instruction_repairs
    publications = entry_authority.assembly.frozen.configuration.publication_ids

    holder = SimpleNamespace(publications=publications, revision=configured.revision)
    ask = AgentInstructionRepairRequest(idempotency_key="repair-1")
    good = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [("全部通过", True, True), ("天气", False, False)],
    )
    with pytest.raises(AgentError, match="instruction_repair_nothing_repairable"):
        repairs.request(good.id, ask, subject=owner, trace_id=uuid4())

    failing = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [("我要查", True, True), ("没人懂", True, False), ("写诗", False, True)],
    )
    pending = services.routing_evaluations.request(
        configured.id,
        request_for(holder, [("还没跑", publications[0])], "eval-pending"),  # type: ignore[arg-type]
        subject=owner,
        trace_id=uuid4(),
    )
    with pytest.raises(AgentError, match="instruction_repair_run_incomplete"):
        repairs.request(pending.id, ask, subject=owner, trace_id=uuid4())

    with pytest.raises(AccessDeniedError):
        repairs.request(failing.id, ask, subject=other, trace_id=uuid4())
    models.model = None
    with pytest.raises(AgentError, match="instruction_repair_model_unavailable"):
        repairs.request(failing.id, ask, subject=owner, trace_id=uuid4())
    models.model = model()

    repair = repairs.request(failing.id, ask, subject=owner, trace_id=uuid4())
    assert repair.run_id == failing.id and repair.actor_id == owner.id
    assert repair.agent_version_id == failing.agent_version_id
    assert repair.current_instruction == entry_authority.assembly.frozen.configuration.instruction
    assert repair.model == models.model
    assert repairs.request(failing.id, ask, subject=owner, trace_id=uuid4()) == repair
    assert count(repair_database, "platform_agent.instruction_repair_outbox") == 1
    assert generator.calls == []
    readback = repairs.read(repair.id, subject=owner, trace_id=uuid4())
    assert readback.state == "pending" and readback.result is None
    with pytest.raises(AccessDeniedError):
        repairs.read(repair.id, subject=other, trace_id=uuid4())

    path = f"/v1/routing-evaluations/{failing.id}/repairs"
    body = {"idempotency_key": "repair-http"}
    with pytest.raises(AgentError, match="instruction_repair_in_progress"):
        repairs.request(
            failing.id,
            AgentInstructionRepairRequest(idempotency_key="repair-second"),
            subject=owner,
            trace_id=uuid4(),
        )
    status, rejected = access_request(app, "POST", path, body, headers=bearer("reader-token"))  # type: ignore[arg-type]
    assert status == 409 and isinstance(rejected, dict)
    assert rejected["code"] == "instruction_repair_in_progress"
    created = {"id": str(repair.id)}
    read_path = "/v1/instruction-repairs/" + str(created["id"])
    status, read = access_request(app, "GET", read_path, headers=bearer("reader-token"))  # type: ignore[arg-type]
    assert status == 200 and isinstance(read, dict) and read["state"] == "pending"
    status, listed = access_request(app, "GET", path, headers=bearer("reader-token"))  # type: ignore[arg-type]
    assert status == 200 and isinstance(listed, list) and len(listed) == 1
    assert access_request(app, "GET", read_path)[0] == 401  # type: ignore[arg-type]
    assert access_request(app, "GET", read_path, headers=bearer("admin-token"))[0] == 403  # type: ignore[arg-type]
    assert access_request(app, "POST", path, body, headers=bearer("admin-token"))[0] == 403  # type: ignore[arg-type]


def test_worker_makes_one_call_stores_only_the_result_and_never_the_provider_text(
    repair_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, intent, _ = build(repair_database, entry_authority, models, generator)
    owner = entry_authority.assembly.source.subject
    failing = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [("我要查", True, True), ("没人懂", True, False), ("写诗", False, True)],
    )
    repair = services.instruction_repairs.request(
        failing.id,
        AgentInstructionRepairRequest(idempotency_key="w1"),
        subject=owner,
        trace_id=uuid4(),
    )
    worker = AgentInstructionRepairWorker(services.instruction_repairs)
    generator.output = InstructionRepairOutput(
        instruction="  新的说明  ", rationale=" 补充了适用范围 "
    )
    result = worker.run(repair.id)
    assert (result.instruction, result.rationale, result.error_code) == (
        "新的说明",
        "补充了适用范围",
        None,
    )
    assert worker.run(repair.id) == result and len(generator.calls) == 1
    prompt = generator.calls[0]
    assert prompt["schema"] == "agent-instruction-repair-prompt/1"
    failed = prompt["failed_cases"]
    assert isinstance(failed, list) and {
        item["utterance"]: item["category"] for item in failed
    } == {
        "没人懂": "not_recognized",
        "写诗": "negative_matched",
    }
    assert all(set(item) == {"utterance", "expected", "category", "selected"} for item in failed)
    passed = prompt["passed_cases"]
    assert isinstance(passed, list) and [item["utterance"] for item in passed] == ["我要查"]
    readback = services.instruction_repairs.read(repair.id, subject=owner, trace_id=uuid4())
    assert readback.state == "completed"
    assert count(repair_database, "platform_agent.instruction_repair_outbox") == 2

    for key, output, code in (
        (
            "w2",
            InstructionRepairOutput(instruction="x" * 4001, rationale="r"),
            "instruction_repair_output_invalid:too_long",
        ),
        ("w3", RuntimeError("secret provider text"), "instruction_repair_failed"),
    ):
        again = services.instruction_repairs.request(
            failing.id,
            AgentInstructionRepairRequest(idempotency_key=key),
            subject=owner,
            trace_id=uuid4(),
        )
        generator.output = output
        outcome = worker.run(again.id)
        assert outcome.error_code == code and outcome.instruction is None
        assert "secret" not in outcome.model_dump_json()
    assert len(generator.calls) == 3


def test_database_guards_are_immutable_and_reject_forged_sources(
    repair_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, intent, _ = build(repair_database, entry_authority, models, generator)
    owner = entry_authority.assembly.source.subject
    failing = completed_run(
        services,
        intent,
        entry_authority,
        configured,
        [("我要查", True, True), ("没人懂", True, False)],
    )
    repairs = services.instruction_repairs
    repair = repairs.request(
        failing.id,
        AgentInstructionRepairRequest(idempotency_key="g1"),
        subject=owner,
        trace_id=uuid4(),
    )
    generator.output = InstructionRepairOutput(instruction="说明", rationale="理由")
    AgentInstructionRepairWorker(repairs).run(repair.id)
    with psycopg.connect(repair_database) as connection:
        for table in (
            "instruction_repairs",
            "instruction_repair_results",
            "instruction_repair_outbox",
        ):
            with pytest.raises(psycopg.Error):
                connection.execute(f"DELETE FROM platform_agent.{table}")  # noqa: S608
            connection.rollback()
            with pytest.raises(psycopg.Error):
                connection.execute(f"UPDATE platform_agent.{table} SET trace_id=trace_id")  # noqa: S608
            connection.rollback()

    forged = repair.model_copy(
        update={"id": uuid4(), "idempotency_key": "forged", "current_instruction": "伪造的当前说明"}
    )
    forged = forged.model_copy(
        update={
            "integrity_hash": snapshot_hash(
                forged.model_dump(mode="json", exclude={"integrity_hash"})
                | {"integrity_hash": "0" * 64}
            )
        }
    )
    forged = forged.model_copy(
        update={"integrity_hash": snapshot_hash(forged.model_dump(mode="json"))}
    )
    with pytest.raises(psycopg.Error):
        repairs.repository.add_repair(forged)
    stranger = repair.model_copy(
        update={
            "id": uuid4(),
            "idempotency_key": "other-actor",
            "actor_id": entry_authority.assembly.source.other.id,
        }
    )
    stranger = stranger.model_copy(
        update={"integrity_hash": snapshot_hash(stranger.model_dump(mode="json"))}
    )
    with pytest.raises(psycopg.Error):
        repairs.repository.add_repair(stranger)
    pending_run = services.routing_evaluations.request(
        configured.id,
        request_for(
            type(
                "H",
                (),
                {
                    "publications": entry_authority.assembly.frozen.configuration.publication_ids,
                    "revision": configured.revision,
                },
            )(),  # type: ignore[arg-type]
            [("未完成", entry_authority.assembly.frozen.configuration.publication_ids[0])],
            "e-open",
        ),
        subject=owner,
        trace_id=uuid4(),
    )
    early = repair.model_copy(
        update={
            "id": uuid4(),
            "run_id": pending_run.id,
            "run_hash": pending_run.integrity_hash,
            "idempotency_key": "early",
        }
    )
    early = early.model_copy(
        update={"integrity_hash": snapshot_hash(early.model_dump(mode="json"))}
    )
    with pytest.raises(psycopg.Error):
        repairs.repository.add_repair(early)

    result = repairs.repository.result(repair.id)
    assert isinstance(result, AgentInstructionRepairResult)
    bad = result.model_copy(
        update={"id": uuid4(), "instruction": None, "rationale": None, "error_code": None}
    )
    with pytest.raises(Exception):  # noqa: B017 -- rejected by model validation or the table check
        repairs.repository.add_result(bad)


def test_latest_completed_matches_version_and_hash_exactly(
    repair_database: str, entry_authority: EntryAuthorityScenario
) -> None:
    models, generator = FakeModels(model()), FakeGenerator()
    configured, services, intent, _ = build(repair_database, entry_authority, models, generator)
    repository = services.routing_evaluations.repository
    version = entry_authority.assembly.frozen
    assert repository.latest_completed(version.id, version.integrity_hash) is None
    first = completed_run(
        services, intent, entry_authority, configured, [("一", True, True), ("二", False, False)]
    )
    second = completed_run(
        services, intent, entry_authority, configured, [("三", True, False), ("四", False, False)]
    )
    latest = repository.latest_completed(version.id, version.integrity_hash)
    assert latest is not None and latest.id == second.id and latest.id != first.id
    assert repository.latest_completed(uuid4(), version.integrity_hash) is None
    assert repository.latest_completed(version.id, "f" * 64) is None


def test_tables_migrate_down_and_up_again_when_empty(repair_database: str) -> None:
    with psycopg.connect(repair_database) as connection:
        connection.execute(TABLES_DOWN)
    with psycopg.connect(repair_database) as connection:
        connection.execute(TABLES_UP)
    assert count(repair_database, "platform_agent.instruction_repairs") == 0


UP_0144 = (MIGRATION_ROOT / "0144_instruction_repair_data_qa_only.up.sql").read_text(
    encoding="utf-8"
)
DOWN_0144 = (MIGRATION_ROOT / "0144_instruction_repair_data_qa_only.down.sql").read_text(
    encoding="utf-8"
)


def test_a_repair_of_a_data_qa_only_agent_needs_migration_0144(repair_database: str) -> None:
    from datetime import UTC, datetime

    from psycopg.types.json import Jsonb

    from agent_platform_api.agent.instruction_repair_domain import (
        AgentInstructionRepair,
        InstructionRepairModel,
    )
    from agent_platform_api.persistence.agent_instruction_repair_repository import (
        PostgresAgentInstructionRepairRepository,
    )

    draft = AgentInstructionRepair(
        id=uuid4(),
        run_id=uuid4(),
        run_hash="a" * 64,
        configuration_id=uuid4(),
        agent_id=uuid4(),
        agent_version_id=uuid4(),
        agent_hash="b" * 64,
        capabilities=(),  # a 问数-only agent assembles no business capability
        current_instruction="只回答设备问数",
        model=InstructionRepairModel(
            registry_id=uuid4(), approval_reference="model-usage-approval/x@1", approved_by=uuid4()
        ),
        idempotency_key="data-qa-only",
        actor_id=uuid4(),
        trace_id=uuid4(),
        created_at=datetime.now(UTC),
        integrity_hash="0" * 64,
    )
    value = draft.model_copy(
        update={"integrity_hash": snapshot_hash(draft.model_dump(mode="json"))}
    )

    def insert(connection: psycopg.Connection) -> None:
        # triggers and foreign keys off (replica role): only the table CHECK is under test
        connection.execute("SET session_replication_role = replica")
        connection.execute(
            "INSERT INTO platform_agent.instruction_repairs (id,run_id,run_hash,configuration_id,"
            "agent_id,agent_version_id,agent_hash,actor_id,trace_id,key,created_at,"
            "integrity_hash,payload) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            (
                value.id, value.run_id, value.run_hash, value.configuration_id, value.agent_id,
                value.agent_version_id, value.agent_hash, value.actor_id, value.trace_id,
                value.idempotency_key, value.created_at, value.integrity_hash,
                Jsonb(value.model_dump(mode="json")),
            ),
        )  # fmt: skip

    with psycopg.connect(repair_database) as connection:
        with pytest.raises(psycopg.errors.CheckViolation):  # 0086 requires >= 1 capability
            insert(connection)
        connection.rollback()
        connection.execute(UP_0144)
        connection.commit()
        insert(connection)
        connection.commit()
    stored = PostgresAgentInstructionRepairRepository(repair_database).repair(value.id)
    assert stored == value and stored.capabilities == ()  # read back, integrity verified
    with psycopg.connect(repair_database) as connection:
        with pytest.raises(psycopg.Error, match="without capabilities"):
            connection.execute(DOWN_0144)  # append-only evidence blocks the rollback
        connection.rollback()
