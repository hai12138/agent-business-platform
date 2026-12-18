"""A channel-only new version keeps the routing test of the earlier version it equals."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, Mock
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.domain import AgentConfiguration, AgentVersion, AssembledCapability
from agent_platform_api.agent.routing_carry import routing_run, routing_signature
from agent_platform_api.agent.routing_evaluation import AgentRoutingEvaluations
from agent_platform_api.agent.runtime_composition import AgentRuntimeServices
from agent_platform_api.release_governance.source import PlatformReleaseSource

A = UUID(int=1)
AGENT = uuid4()


def capability(digest: str = "a" * 64) -> AssembledCapability:
    return AssembledCapability(
        publication_id=A, candidate_id=UUID(int=3), digest=digest, business_id=UUID(int=4),
        business_version_id=UUID(int=5), business_hash="b" * 64, capability_id=UUID(int=6),
        capability_version="1",
    )  # fmt: skip


def version(
    revision: int,
    *,
    channels: tuple[str, ...] = ("web", "h5"),
    digest: str = "a" * 64,
    **changes: Any,
) -> AgentVersion:
    configuration = AgentConfiguration(
        name="采购",
        publication_ids=(A,),
        channel_intent=channels,
        **changes,  # type: ignore[arg-type]
    )
    return AgentVersion(
        id=uuid4(), agent_id=AGENT, revision=revision, configuration=configuration,
        capabilities=(capability(digest),), integrity_hash=f"{revision:064x}", actor_id=uuid4(),
        trace_id=uuid4(), frozen_at=datetime.now(UTC),
    )  # fmt: skip


class Runs:
    def __init__(self, completed: dict[UUID, SimpleNamespace]) -> None:
        self.completed, self.asked = completed, []  # type: ignore[var-annotated]

    def latest_completed(self, version_id: UUID, agent_hash: str) -> Any:
        self.asked.append(version_id)
        return self.completed.get(version_id)


def run() -> SimpleNamespace:
    return SimpleNamespace(id=uuid4(), integrity_hash="c" * 64)


def test_the_signature_ignores_only_the_channels() -> None:
    base = version(1)
    assert routing_signature(version(2, channels=("web", "h5", "wechat"))) == routing_signature(
        base
    )
    for other in (
        version(2, instruction="新说明"),
        version(2, digest="f" * 64),
        version(2, data_qa_models=(uuid4(),)),
        version(2, description="x"),
        version(2, base_capabilities=("browser",)),  # type: ignore[arg-type]
    ):
        assert routing_signature(other) != routing_signature(base), other


def test_a_channel_only_version_carries_the_earlier_completed_run() -> None:
    older, newer = version(1), version(2, channels=("web", "h5", "wechat"))
    earlier_run = run()
    found = routing_run(Runs({older.id: earlier_run}), newer, lambda: (older, newer))  # type: ignore[arg-type]
    assert found is not None and found.carried and found.run is earlier_run
    assert found.version.id == older.id


@pytest.mark.parametrize(
    "different",
    [
        {"instruction": "新说明"},
        {"digest": "e" * 64},
        {"data_qa_models": (UUID(int=9),)},
        {"description": "x"},
    ],
)
def test_any_other_difference_does_not_carry(different: dict[str, Any]) -> None:
    older, newer = version(1, **different), version(2)
    repository = Runs({older.id: run()})
    assert routing_run(repository, newer, lambda: (older, newer)) is None  # type: ignore[arg-type]


def test_the_versions_own_run_wins_over_an_older_passing_run() -> None:
    older, newer = version(1), version(2, channels=("web", "h5", "wechat"))
    own, earlier = run(), run()
    repository = Runs({older.id: earlier, newer.id: own})
    found = routing_run(
        repository, newer, lambda: (_ for _ in ()).throw(AssertionError("no listing"))
    )  # type: ignore[arg-type]
    assert found is not None and not found.carried and found.run is own


def test_the_newest_equal_version_with_a_run_is_used_and_only_ten_are_searched() -> None:
    versions = [version(index) for index in range(1, 14)]
    current = version(14)
    oldest_run = run()
    repository = Runs({versions[0].id: oldest_run})  # revision 1: 13 back, beyond the 10 searched
    assert routing_run(repository, current, lambda: (*versions, current)) is None  # type: ignore[arg-type]
    newest_run = run()
    repository = Runs({versions[3].id: run(), versions[8].id: newest_run})
    found = routing_run(repository, current, lambda: (*versions, current))  # type: ignore[arg-type]
    assert found is not None and found.run is newest_run and found.version.revision == 9


def release_reader(repository: Runs, versions: tuple[AgentVersion, ...]) -> PlatformReleaseSource:
    runtime = Mock(spec=AgentRuntimeServices)
    runtime.routing_evaluations = MagicMock()
    runtime.routing_evaluations.repository.latest_completed.side_effect = (
        repository.latest_completed
    )
    runtime.routing_evaluations.repository.results.return_value = tuple(
        SimpleNamespace(case_index=index, verdict="passed") for index in range(2)
    )
    runtime.routing_evaluations.repository.overrides.return_value = ()
    assembly = Mock()
    assembly.repository.versions.return_value = versions
    return PlatformReleaseSource(assembly, runtime)


def passing_run() -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid4(), integrity_hash="c" * 64, created_at=datetime(2026, 12, 19, tzinfo=UTC),
        capabilities=(SimpleNamespace(publication_id=A),),
        cases=(
            SimpleNamespace(expected_publication_id=A),
            SimpleNamespace(expected_publication_id=None),
        ),
    )  # fmt: skip


def test_the_release_check_passes_on_the_carried_run_and_records_its_source() -> None:
    older, newer = version(1), version(2, channels=("web", "h5", "wechat"))
    earlier = passing_run()
    reader = release_reader(Runs({older.id: earlier}), (older, newer))
    check = reader._routing_check(SimpleNamespace(version=newer))  # type: ignore[arg-type]  # noqa: SLF001
    assert check.passed and check.source_id == earlier.id
    assert check.carried_from_version_id == older.id


def test_the_release_check_fails_when_the_instruction_differs() -> None:
    older, newer = version(1), version(2, instruction="新说明")
    reader = release_reader(Runs({older.id: passing_run()}), (older, newer))
    check = reader._routing_check(SimpleNamespace(version=newer))  # type: ignore[arg-type]  # noqa: SLF001
    assert not check.passed and check.source_id is None and check.carried_from_version_id is None


def test_an_own_run_is_used_even_if_an_older_run_passes() -> None:
    older, newer = version(1), version(2, channels=("web", "h5", "wechat"))
    own = passing_run()
    reader = release_reader(Runs({older.id: passing_run(), newer.id: own}), (older, newer))
    check = reader._routing_check(SimpleNamespace(version=newer))  # type: ignore[arg-type]  # noqa: SLF001
    assert check.source_id == own.id and check.carried_from_version_id is None


def test_the_gate_readback_needs_the_test_runtime_read_authority() -> None:
    older, newer = version(1), version(2, channels=("web", "h5", "wechat"))
    earlier = passing_run()
    repository = MagicMock()
    repository.latest_completed.side_effect = Runs({older.id: earlier}).latest_completed
    repository.results.return_value = tuple(
        SimpleNamespace(case_index=index, verdict="passed") for index in range(2)
    )
    repository.overrides.return_value = ()
    entry = MagicMock()
    entry.administration.read.return_value = SimpleNamespace(
        agent_id=AGENT, agent_version_id=newer.id
    )
    service = AgentRoutingEvaluations.__new__(AgentRoutingEvaluations)
    service.repository, service.entry = repository, entry
    assembly = MagicMock()
    assembly.version.return_value = newer
    assembly.repository.versions.return_value = (older, newer)
    subject, trace, configuration = SimpleNamespace(), uuid4(), uuid4()
    readback = service.release_gate(configuration, assembly, subject=subject, trace_id=trace)  # type: ignore[arg-type]
    entry.administration.authority.require_platform.assert_called_once_with(
        subject, "agent_test_runtime", "read", newer.id, trace
    )
    assert readback is not None and readback.carried and readback.revision == 1
    assert readback.run_id == earlier.id and readback.gate.passed


def test_the_gate_route_is_registered_in_the_authorization_catalog() -> None:
    from agent_platform_api.authorization import http as authorization_http

    found = authorization_http._route(  # noqa: SLF001
        "GET", "/v1/agent-runtime-configurations/abc/routing-gate", b"{}"
    )
    assert found.operation is None  # authenticated here; the service applies the read authority
    post = authorization_http._route(  # noqa: SLF001
        "POST", "/v1/agent-runtime-configurations/abc/routing-gate", b"{}"
    )
    assert post.operation is not None and post.operation.action == "unknown"
