"""Initiator scope: the Business's start capability subjects decide who may start (stage C1)."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

from agent_platform_api.authorization.domain import PrincipalFacts, Subject, SubjectKind
from agent_platform_api.business.domain import SubjectPerson
from agent_platform_api.runtime.authorization import RuntimeAuthorization


def principal(user) -> PrincipalFacts:  # type: ignore[no-untyped-def]
    return PrincipalFacts(Subject(user, SubjectKind.HUMAN), enabled=True)


def authorization(scope):  # type: ignore[no-untyped-def]
    runtime = SimpleNamespace(start_scope=lambda business, version: scope)
    return RuntimeAuthorization(None, None, None, runtime=runtime)  # type: ignore[arg-type]


DEPLOYMENT = SimpleNamespace(business_id=uuid4(), version_id=uuid4())


def test_no_declared_scope_means_every_member_may_start() -> None:
    assert authorization(()).__dict__ is not None
    assert authorization(())._initiator_allowed(principal(uuid4()), DEPLOYMENT) is None  # type: ignore[arg-type]


def test_declared_person_scope_admits_only_listed_people() -> None:
    allowed, other = uuid4(), uuid4()
    scope = (SubjectPerson(kind="person", user_ids=(allowed,)),)
    check = authorization(scope)._initiator_allowed
    assert check(principal(allowed), DEPLOYMENT) is True  # type: ignore[arg-type]
    assert check(principal(other), DEPLOYMENT) is False  # type: ignore[arg-type]
