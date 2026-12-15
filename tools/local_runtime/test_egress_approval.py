"""The per-business egress approval made when a model is selected for an analyst conversation."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import pytest

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.provider_execution.domain import ExecutionError
from tools.local_runtime import egress_approval

BUSINESS, MIMO, DEEPSEEK, REGISTRY = (uuid4() for _ in range(4))
ACTOR = Subject(uuid4(), SubjectKind.HUMAN)


def platform_policy() -> EgressPolicy:
    return EgressPolicy(
        id=uuid4(), revision=5, scope="platform", environment="TEST",
        destinations=(MIMO, DEEPSEEK), classifications=("Public", "Internal"),
    )  # fmt: skip


def business_policy(destination: UUID, *, revision: int = 1) -> EgressPolicy:
    return EgressPolicy(
        id=uuid5(NAMESPACE_URL, f"s6-dsh-core:{destination}:{BUSINESS}"),
        revision=revision, scope="business", business_id=BUSINESS, environment="TEST",
        destinations=(destination,), classifications=("Public",),
    )  # fmt: skip


class Repository:
    def __init__(self, *policies: EgressPolicy) -> None:
        self.rows = list(policies)
        self.saved: list[EgressPolicy] = []

    def policies(self) -> tuple[EgressPolicy, ...]:
        return tuple(self.rows)

    def save(self, policy: EgressPolicy, **_kwargs: Any) -> None:
        self.saved.append(policy)


def select(
    monkeypatch: pytest.MonkeyPatch, destination: UUID, *policies: EgressPolicy
) -> Repository:
    repository = Repository(platform_policy(), *policies)
    monkeypatch.setattr(
        egress_approval, "PostgresEgressRepository", lambda _dsn: repository
    )

    @contextmanager
    def connection(_dsn: str) -> Any:
        yield None

    monkeypatch.setattr(egress_approval, "platform_connection", connection)
    allowed = SimpleNamespace(allowed=True)
    probe = SimpleNamespace(
        dsn="unused",
        policy=lambda _registry: SimpleNamespace(
            allow_analyst=True, destination=SimpleNamespace(resource_id=destination)
        ),
        access=SimpleNamespace(
            directory=SimpleNamespace(
                principal=lambda _subject: None, resource=lambda *_a: None
            ),
            authorization=SimpleNamespace(authorize=lambda *_a, **_k: allowed),
            repository=SimpleNamespace(
                policy_snapshot=lambda: SimpleNamespace(
                    initialized=True, policies=(), version=1
                ),
                append_audit=lambda _decision: None,
            ),
        ),
    )
    egress_approval.approval(probe)(BUSINESS, uuid4(), ACTOR, uuid4(), REGISTRY)
    return repository


def test_the_first_model_of_a_business_gets_its_policy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository = select(monkeypatch, MIMO)
    assert [p.id for p in repository.saved] == [business_policy(MIMO).id]


def test_a_second_model_is_refused_by_the_first_models_policy_and_the_log_says_why(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ExecutionError) as refused:
        select(monkeypatch, DEEPSEEK, business_policy(MIMO))
    assert str(refused.value) == "provider_egress_denied"
    assert refused.value.egress_code == "egress_restricted"  # type: ignore[attr-defined]


def test_an_unchanged_policy_whose_revision_moved_on_is_reported_as_changed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    with pytest.raises(ExecutionError) as refused:
        select(monkeypatch, MIMO, business_policy(MIMO, revision=2))
    assert refused.value.egress_code == "business_policy_changed"  # type: ignore[attr-defined]
