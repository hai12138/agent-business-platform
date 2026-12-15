"""Selecting a model for an analyst conversation checks the person, and no longer writes egress rules."""

from __future__ import annotations

from contextlib import contextmanager
from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.provider_execution.domain import ExecutionError
from tools.local_runtime import egress_approval

BUSINESS, DESTINATION, REGISTRY = uuid4(), uuid4(), uuid4()
HUMAN = Subject(uuid4(), SubjectKind.HUMAN)


def probe(*, allowed: bool = True, allow_analyst: bool = True) -> Any:
    return SimpleNamespace(
        dsn="unused",
        policy=lambda _registry: SimpleNamespace(
            allow_analyst=allow_analyst,
            destination=SimpleNamespace(resource_id=DESTINATION),
        ),
        access=SimpleNamespace(
            directory=SimpleNamespace(
                principal=lambda _s: None, resource=lambda *_a: None
            ),
            authorization=SimpleNamespace(
                authorize=lambda *_a, **_k: SimpleNamespace(allowed=allowed)
            ),
            repository=SimpleNamespace(
                policy_snapshot=lambda: SimpleNamespace(
                    initialized=True, policies=(), version=1
                ),
                append_audit=lambda _decision: None,
            ),
        ),
    )


@pytest.fixture(autouse=True)
def no_database(monkeypatch: pytest.MonkeyPatch) -> None:
    @contextmanager
    def connection(_dsn: str) -> Any:
        yield None

    monkeypatch.setattr(egress_approval, "platform_connection", connection)


def test_a_person_who_may_propose_passes_and_nothing_is_written(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    assert not hasattr(egress_approval, "PostgresEgressRepository")
    egress_approval.approval(probe())(BUSINESS, uuid4(), HUMAN, uuid4(), REGISTRY)


def test_the_selection_still_needs_a_human_who_may_propose_and_an_approved_model() -> (
    None
):
    with pytest.raises(AccessDeniedError):
        egress_approval.approval(probe())(
            BUSINESS, uuid4(), Subject(uuid4(), SubjectKind.SERVICE), uuid4(), REGISTRY
        )
    with pytest.raises(AccessDeniedError):
        egress_approval.approval(probe(allowed=False))(
            BUSINESS, uuid4(), HUMAN, uuid4(), REGISTRY
        )
    with pytest.raises(ExecutionError, match="provider_business_unapproved"):
        egress_approval.approval(probe(allow_analyst=False))(
            BUSINESS, uuid4(), HUMAN, uuid4(), REGISTRY
        )
