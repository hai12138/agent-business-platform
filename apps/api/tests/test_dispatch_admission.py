from collections.abc import Iterator
from uuid import UUID, uuid4

import psycopg
import pytest
from publication_fixtures import publication_scenario
from runtime_aggregation_fixtures import aggregation_scenario
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_aggregation import observe_synthetic_engine
from test_runtime_dispatch import ExternalEngine
from test_runtime_postgres import runtime_database as runtime_database
from test_runtime_task_effects import TaskEngine

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.persistence.dispatch_admission_migrations import (
    DispatchAdmissionMigrationRunner,
)
from agent_platform_api.runtime.admission import DispatchAdmission
from agent_platform_api.runtime.dispatch import RuntimeDispatcher
from agent_platform_api.runtime.domain import BusinessStart, CommandReceipt
from agent_platform_api.runtime.service import RuntimeService
from agent_platform_api.runtime.task_dispatch import TaskDispatcher

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def admission_database(publication_database: str) -> Iterator[str]:
    runner = DispatchAdmissionMigrationRunner(publication_database)
    runner.up()
    try:
        yield publication_database
    finally:
        runner.down()


class AdmissionPort:
    """Explicit external admission boundary; no production-private method replacement."""

    def __init__(self, reference: UUID, *, deny_at: int | None = None) -> None:
        self.reference, self.deny_at = reference, deny_at
        self.calls: list[UUID] = []

    def require(self, admission: DispatchAdmission, receipt: CommandReceipt) -> None:
        assert admission.authority == "business_capability"
        assert admission.reference_id == self.reference
        self.calls.append(receipt.id)
        if len(self.calls) == self.deny_at:
            raise AccessDeniedError()


@pytest.mark.parametrize("mode", ["missing", "first_denial", "last_denial", "success", "unknown"])
def test_guarded_start_never_dispatches_without_current_admission(
    admission_database: str, mode: str
) -> None:
    scenario = publication_scenario(admission_database)
    human = scenario.services.testing.queries.human
    repo = human.runtime
    runtime = RuntimeService(repo, human.versions)
    deployment = runtime.deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="deploy",
        trace_id=uuid4(),
    )
    engine = ExternalEngine(
        repo.deployment(deployment.target_id).process_key, lost_start=mode == "unknown"
    )
    assert (
        RuntimeDispatcher(repo, engine, human.authorization).dispatch(deployment.id).state
        == "succeeded"
    )
    reference = uuid4()
    with repo.transaction():
        command = runtime.start(
            BusinessStart(
                deployment_id=deployment.target_id, source="admin_test", idempotency_key="guarded"
            ),
            actor_id=scenario.subject.id,
            trace_id=uuid4(),
        )
        repo.bind_admission(
            command.id, DispatchAdmission(authority="business_capability", reference_id=reference)
        )
    port = AdmissionPort(reference, deny_at={"first_denial": 1, "last_denial": 2}.get(mode))
    worker = RuntimeDispatcher(
        repo, engine, human.authorization, admission=None if mode == "missing" else port
    )
    result = worker.dispatch(command.id)
    if mode in ("missing", "first_denial", "last_denial"):
        assert result.state == "failed"
        assert engine.instances == []
    else:
        assert len(port.calls) == 2
        assert len(engine.instances) == 1
        if mode == "unknown":
            assert result.state == "outcome_unknown"
            # Read-only reconciliation may recover facts without re-authorizing an effect.
            result = RuntimeDispatcher(repo, engine, human.authorization).reconcile(command.id)
        assert result.state == "succeeded"
        assert worker.dispatch(command.id) == result
        assert len(engine.instances) == 1
    assert repo.admission(command.id) == DispatchAdmission(
        authority="business_capability", reference_id=reference
    )


def test_admission_transaction_rollback_and_fixture_migration(admission_database: str) -> None:
    scenario = publication_scenario(admission_database)
    repo = scenario.services.testing.queries.human.runtime
    runtime = RuntimeService(repo, scenario.services.testing.queries.human.versions)
    with pytest.raises(RuntimeError, match="abort"):
        with repo.transaction():
            deployment = runtime.deploy(
                scenario.version.business_id,
                scenario.version.id,
                actor_id=scenario.subject.id,
                key="rolled-back",
                trace_id=uuid4(),
            )
            repo.bind_admission(
                deployment.id,
                DispatchAdmission(authority="business_capability", reference_id=uuid4()),
            )
            raise RuntimeError("abort")
    assert repo.existing(scenario.subject.id, "rolled-back") is None
    runner = DispatchAdmissionMigrationRunner(admission_database)
    runner.up()
    runner.down()
    assert not runner.is_applied()
    runner.up()
    assert runner.is_applied()


@pytest.mark.parametrize(
    "mode", ["missing", "first_denial", "last_denial", "success", "local_recovery"]
)
def test_task_dispatch_and_local_recovery_enforce_admission(
    admission_database: str, mode: str
) -> None:
    scenario = aggregation_scenario(
        admission_database, "multi_person" if mode == "local_recovery" else "designated"
    )
    task = observe_synthetic_engine(scenario)
    runtime = scenario.actions.human.runtime
    reference = uuid4()
    with runtime.transaction():
        command = scenario.submit(task.id, scenario.humans[0])
        runtime.bind_admission(
            command.id, DispatchAdmission(authority="business_capability", reference_id=reference)
        )
    engine = TaskEngine()
    port = AdmissionPort(reference, deny_at={"first_denial": 1, "last_denial": 2}.get(mode))
    worker = TaskDispatcher(
        scenario.actions, engine, admission=None if mode in ("missing", "local_recovery") else port
    )
    if mode == "local_recovery":
        assert scenario.actions.commands.command(command.id).engine_action == "none"
        scenario.actions.commands.advance(command, "dispatching")
        result = worker.reconcile(command.id)
    else:
        result = worker.dispatch(command.id)
    assert result.state == ("succeeded" if mode == "success" else "failed")
    assert engine.writes == (1 if mode == "success" else 0)
    if mode != "success":
        assert scenario.actions.human.tasks.task(task.id).participants[0].state != "completed"


def test_admission_is_immutable_and_down_refuses_downstream_reference(
    admission_database: str,
) -> None:
    scenario = publication_scenario(admission_database)
    human = scenario.services.testing.queries.human
    command = RuntimeService(human.runtime, human.versions).deploy(
        scenario.version.business_id,
        scenario.version.id,
        actor_id=scenario.subject.id,
        key="immutable",
        trace_id=uuid4(),
    )
    human.runtime.bind_admission(
        command.id, DispatchAdmission(authority="business_capability", reference_id=uuid4())
    )
    for statement in (
        "UPDATE platform_runtime.command_admissions SET reference_id=%s WHERE command_id=%s",
        "DELETE FROM platform_runtime.command_admissions WHERE reference_id<>%s AND command_id=%s",
    ):
        with (
            pytest.raises(psycopg.DatabaseError),
            psycopg.connect(admission_database) as connection,
        ):
            connection.execute(statement, (uuid4(), command.id))
    with psycopg.connect(admission_database) as connection:
        connection.execute(
            "CREATE TABLE platform_business.admission_rollback_probe "
            "(id uuid REFERENCES platform_runtime.command_admissions(command_id))"
        )
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            DispatchAdmissionMigrationRunner(admission_database).down()
        assert human.runtime.admission(command.id) is not None
    finally:
        with psycopg.connect(admission_database) as connection:
            connection.execute("DROP TABLE platform_business.admission_rollback_probe")
