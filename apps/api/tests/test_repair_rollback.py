from contextlib import nullcontext
from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.repair_rollback import (
    AgentRepairRollback,
    RepairRollbackRequest,
    left_unreverted,
    restore_cases,
)
from agent_platform_api.agent.routing_evaluation_domain import AgentRoutingEvaluationCase

P1, P2, P3 = UUID(int=1), UUID(int=2), UUID(int=3)
V1, V2 = UUID(int=11), UUID(int=12)


def test_rewritten_cases_return_to_their_original_utterance_and_others_stay() -> None:
    cases = (
        AgentRoutingEvaluationCase(
            utterance="新话术",
            expected_publication_id=P1,
            rewritten_from="原话术",
            follow_up="补充",
        ),
        AgentRoutingEvaluationCase(utterance="保持", expected_publication_id=None),
    )
    restored, indexes = restore_cases(cases)
    assert indexes == (0,)
    assert restored[0].utterance == "原话术" and restored[0].rewritten_from is None
    assert restored[0].expected_publication_id == P1 and restored[0].follow_up == "补充"
    assert restored[1] == cases[1]


def test_changes_that_are_not_reverted_are_listed() -> None:
    changes = left_unreverted((P1, P2), (P1, P3), frozenset({V1}), frozenset({V1, V2}))
    assert [(c.kind, c.publication_id, c.business_version_id) for c in changes] == [
        ("capability_added", P3, None),
        ("capability_removed", P2, None),
        ("business_version_changed", None, V2),
    ]
    assert left_unreverted((P1,), (P1,), frozenset({V1}), frozenset({V1})) == ()


class Versions:
    def __init__(self) -> None:
        self.rows: dict[UUID, SimpleNamespace] = {}
        self.created = 0

    def version(self, agent_id: UUID, version_id: UUID, **_k: object) -> SimpleNamespace:
        return self.rows[version_id]

    def versions(self, agent_id: UUID, **_k: object) -> list[SimpleNamespace]:
        return list(self.rows.values())

    def get(self, agent_id: UUID, **_k: object) -> SimpleNamespace:
        return SimpleNamespace(
            revision=7, configuration=SimpleNamespace(model_copy=lambda update: update)
        )

    def update(self, agent_id: UUID, expected: int, config: dict, **_k: object) -> SimpleNamespace:
        self.pending = config
        return SimpleNamespace(revision=expected + 1)

    def freeze(self, agent_id: UUID, expected: int, **_k: object) -> SimpleNamespace:
        self.created += 1
        row = version(9, self.pending["instruction"], self.pending["publication_ids"])
        self.rows[row.id] = row
        return row


def version(revision: int, instruction: str, publications: tuple[UUID, ...]) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(),
        revision=revision,
        configuration=SimpleNamespace(instruction=instruction, publication_ids=publications),
        capabilities=(),
    )


def service(
    repaired_cases: tuple[AgentRoutingEvaluationCase, ...],
) -> tuple[AgentRepairRollback, Versions, SimpleNamespace, SimpleNamespace]:
    assembly = Versions()
    base = version(3, "原说明", (P1,))
    repaired = version(5, "新说明", (P1, P3))
    assembly.rows = {base.id: base, repaired.id: repaired}
    run = SimpleNamespace(
        environment="TEST",
        agent_id=uuid4(),
        agent_version_id=repaired.id,
        configuration_id=uuid4(),
        cases=repaired_cases,
    )
    configured: list[int] = []
    stored: dict[UUID, SimpleNamespace] = {}

    def find(version_id: UUID) -> SimpleNamespace | None:
        return stored.get(version_id)

    def configure(
        agent_id: UUID, version_id: UUID, expected: int, policy: object, **_k: object
    ) -> SimpleNamespace:
        configured.append(expected)
        config = SimpleNamespace(id=uuid4(), revision=1)
        stored[version_id] = config
        return config

    administration = SimpleNamespace(
        repository=SimpleNamespace(find=find),
        read=lambda *_a, **_k: SimpleNamespace(policy="policy"),
        configure=configure,
    )
    evaluations = SimpleNamespace(
        repository=SimpleNamespace(transaction=nullcontext),
        _owned=lambda *_a, **_k: run,
    )
    built = AgentRepairRollback(evaluations, assembly, administration)  # type: ignore[arg-type]
    built.base_id = base.id  # type: ignore[attr-defined]
    return built, assembly, run, administration


def request(built: AgentRepairRollback, key: str = "k1") -> RepairRollbackRequest:
    return RepairRollbackRequest(base_agent_version_id=built.base_id, idempotency_key=key)  # type: ignore[attr-defined]


def test_rollback_creates_one_version_and_configuration_then_is_idempotent() -> None:
    cases = (
        AgentRoutingEvaluationCase(utterance="新", expected_publication_id=P1, rewritten_from="旧"),
    )
    built, assembly, run, _administration = service(cases)
    first = built.rollback(uuid4(), request(built), subject=object(), trace_id=uuid4())  # type: ignore[arg-type]
    assert not first.reused and assembly.created == 1 and first.configuration_revision == 1
    assert first.cases[0].utterance == "旧" and first.restored_case_indexes == (0,)
    assert [c.kind for c in first.left_unreverted] == ["capability_added"]
    again = built.rollback(uuid4(), request(built, "k2"), subject=object(), trace_id=uuid4())  # type: ignore[arg-type]
    assert (
        again.reused and assembly.created == 1 and again.agent_version_id == first.agent_version_id
    )
    assert again.configuration_id == first.configuration_id


def test_rollback_refuses_a_base_that_is_not_older_or_a_non_test_run() -> None:
    built, assembly, run, _administration = service(())
    newest = max(assembly.rows.values(), key=lambda row: row.revision)
    with pytest.raises(AgentError, match="repair_rollback_base_invalid"):
        built.rollback(
            uuid4(),
            RepairRollbackRequest(base_agent_version_id=newest.id, idempotency_key="k"),
            subject=object(),
            trace_id=uuid4(),
        )  # type: ignore[arg-type]
    run.environment = "PROD"
    with pytest.raises(AgentError, match="repair_rollback_test_only"):
        built.rollback(uuid4(), request(built), subject=object(), trace_id=uuid4())  # type: ignore[arg-type]
