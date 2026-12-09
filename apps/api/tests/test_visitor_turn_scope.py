"""The worker runs a visitor turn inside the scope re-evaluated from the stored mapping."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.agent_session_worker import DshAgentSessionWorker
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.service import ContentService
from agent_platform_api.visitor import scope
from agent_platform_api.visitor.scope import VisitorGrant, current_grant, visitor_scope
from agent_platform_api.visitor.service import LinkUnavailable, VisitorService


@pytest.fixture(autouse=True)
def restore_scope():  # noqa: ANN201
    original = scope.TURN_SCOPE
    yield
    scope.TURN_SCOPE = original


def service_for(link: UUID | None, grant: VisitorGrant, available: bool = True) -> VisitorService:
    service = VisitorService.__new__(VisitorService)
    service.repository = SimpleNamespace(link_for_turn=lambda turn: link)  # type: ignore[assignment]

    def resolve(requested: UUID) -> tuple[object, VisitorGrant, str, object]:
        assert requested == link
        if not available:
            raise LinkUnavailable(True)
        return (object(), grant, "h5", object())

    service.resolve = resolve  # type: ignore[method-assign]
    return service


def worker_probe() -> tuple[DshAgentSessionWorker, list[VisitorGrant | None]]:
    seen: list[VisitorGrant | None] = []
    worker = DshAgentSessionWorker.__new__(DshAgentSessionWorker)
    worker.turn_end = None  # type: ignore[attr-defined]
    worker._run = lambda turn: seen.append(current_grant())  # type: ignore[method-assign] # noqa: SLF001
    return worker, seen


def test_a_visitor_turn_runs_in_the_scope_of_its_still_enabled_link() -> None:
    grant = VisitorGrant(uuid4(), uuid4(), uuid4())
    scope.TURN_SCOPE = service_for(grant.link, grant).turn_scope
    worker, seen = worker_probe()
    worker.run(uuid4())
    assert seen == [grant] and current_grant() is None


def test_a_turn_of_a_disabled_link_never_starts() -> None:
    grant = VisitorGrant(uuid4(), uuid4(), uuid4())
    scope.TURN_SCOPE = service_for(grant.link, grant, available=False).turn_scope
    worker, seen = worker_probe()
    with pytest.raises(LinkUnavailable):
        worker.run(uuid4())
    assert seen == []


def test_a_human_turn_gets_no_scope() -> None:
    grant = VisitorGrant(uuid4(), uuid4(), uuid4())
    scope.TURN_SCOPE = service_for(None, grant).turn_scope
    worker, seen = worker_probe()
    worker.run(uuid4())
    assert seen == [None]
    with visitor_scope(grant):
        assert current_grant() == grant


def test_the_rule_is_off_until_the_visitor_composition_switches_it_on() -> None:
    assert ContentService.visitor_rule is False


def test_content_authority_defers_to_the_visitor_rule_for_system_users_only() -> None:
    verdicts: dict[UUID, bool | None] = {}
    content = ContentService.__new__(ContentService)
    content.visitor_rule = True
    content.repository = SimpleNamespace(  # type: ignore[assignment]
        visitor_may=lambda user, resource, action, identity: verdicts.get(user)
    )
    content.access = SimpleNamespace(  # type: ignore[assignment]
        directory=SimpleNamespace(
            principal=lambda subject: SimpleNamespace(enabled=True, facts_complete=True)
        ),
        repository=SimpleNamespace(policy_snapshot=lambda: SimpleNamespace(initialized=False)),
    )
    allowed, refused, person = uuid4(), uuid4(), uuid4()
    verdicts.update({allowed: True, refused: False})
    human = lambda user: Subject(id=user, kind=SubjectKind.HUMAN)  # noqa: E731
    content.require(human(allowed), "knowledge_asset", "read", uuid4(), "TEST", uuid4())
    with pytest.raises(AccessDeniedError):
        content.require(human(refused), "knowledge_asset", "ingest", uuid4(), "TEST", uuid4())
    with pytest.raises(AccessDeniedError):  # people go on to the normal policy check
        content.require(human(person), "knowledge_asset", "read", uuid4(), "TEST", uuid4())
