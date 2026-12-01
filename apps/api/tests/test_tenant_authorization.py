# ruff: noqa: E501
from __future__ import annotations

from dataclasses import replace
from uuid import UUID, uuid4

import pytest

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.authorization.tenancy import (
    UNRESOLVED,
    TenantView,
    tenant_view,
    view_filter,
)

MANAGES_TENANCY = True
T1, T2, T3 = uuid4(), uuid4(), uuid4()
ROLE = uuid4()


class FakeResolver:
    def __init__(
        self, owners: dict[UUID, UUID | None], people: dict[UUID, tuple[UUID, ...]] | None = None
    ) -> None:
        self.owners, self.people = owners, people or {}

    def tenant_of(self, resource: ResourceFacts):  # type: ignore[no-untyped-def]
        key = resource.business_id or resource.id
        if key is None:
            return None
        return self.owners.get(key, UNRESOLVED)

    def person_tenants(self, user_id: UUID) -> tuple[UUID, ...]:
        return self.people.get(user_id, ())


def principal(*tenants: UUID, roles: tuple[UUID, ...] = ()) -> PrincipalFacts:
    return PrincipalFacts(
        Subject(uuid4(), SubjectKind.HUMAN),
        enabled=True,
        platform_roles=roles,
        tenant_ids=tuple(tenants),
    )


def platform(kind: str, identity: UUID | None) -> ResourceFacts:
    return ResourceFacts(kind, PermissionDomain.PLATFORM, identity, "TEST")


def decide(
    who: PrincipalFacts,
    action: str,
    resource: ResourceFacts,
    resolver: FakeResolver | None,
    policies: tuple[PermissionPolicy, ...] = (),
):  # type: ignore[no-untyped-def]
    service = AuthorizationService(CasbinAuthorizationEngine(), tenants=resolver)
    return service.authorize(
        AuthorizationContext(who, action, resource), policies, policy_version=1
    )


def policy(
    kind: str, action: str, effect: DecisionEffect = DecisionEffect.ALLOW
) -> PermissionPolicy:
    return PermissionPolicy(
        uuid4(), ROLE, PermissionDomain.PLATFORM, action, kind, effect, environment="TEST"
    )


def test_resolver_none_keeps_the_old_decision() -> None:
    asset = uuid4()
    result = decide(principal(T1), "read", platform("knowledge_asset", asset), None)
    assert result.decision is DecisionEffect.DENY and result.decision_code == "no_matching_allow"


def test_tenant_mismatch_and_unresolved_deny() -> None:
    asset, ghost = uuid4(), uuid4()
    resolver = FakeResolver({asset: T2})
    mismatch = decide(principal(T1), "read", platform("knowledge_asset", asset), resolver)
    assert (mismatch.decision, mismatch.decision_code) == (DecisionEffect.DENY, "tenant_mismatch")
    missing = decide(principal(T1), "read", platform("knowledge_asset", ghost), resolver)
    assert missing.decision_code == "tenant_unresolved"


def test_tenant_member_is_granted_in_every_own_tenant() -> None:
    first, second = uuid4(), uuid4()
    resolver = FakeResolver({first: T1, second: T2})
    member = principal(T1, T2)
    for asset in (first, second):
        result = decide(member, "update", platform("knowledge_asset", asset), resolver)
        assert (result.decision, result.decision_code) == (DecisionEffect.ALLOW, "tenant_member")
    assert (
        decide(principal(), "read", platform("knowledge_asset", first), resolver).decision
        is DecisionEffect.DENY
    )


def test_creation_without_id_and_shared_types_need_no_tenant_match() -> None:
    resolver = FakeResolver({})
    assert (
        decide(principal(T1), "create", platform("knowledge_asset", None), resolver).decision
        is DecisionEffect.ALLOW
    )
    assert (
        decide(principal(T1), "read", platform("model_registry", None), resolver).decision
        is DecisionEffect.ALLOW
    )


def test_all_tenants_follows_installation_admin_policy() -> None:
    asset = uuid4()
    resolver = FakeResolver({asset: T3})
    admin_policy = policy("installation_admin", "access")
    admin = principal(roles=(ROLE,))
    result = decide(admin, "read", platform("knowledge_asset", asset), resolver, (admin_policy,))
    assert result.decision is DecisionEffect.ALLOW
    outsider = principal(T1)
    assert (
        decide(
            outsider, "read", platform("knowledge_asset", asset), resolver, (admin_policy,)
        ).decision_code
        == "tenant_mismatch"
    )


def test_no_member_grant_for_structure_writes_or_installation_admin() -> None:
    resolver = FakeResolver({})
    member = principal(T1)
    assert (
        decide(member, "create", platform("organization", None), resolver).decision
        is DecisionEffect.DENY
    )
    assert (
        decide(member, "update", platform("platform_user", None), resolver).decision
        is DecisionEffect.DENY
    )
    assert (
        decide(member, "access", platform("installation_admin", None), resolver).decision
        is DecisionEffect.DENY
    )
    assert (
        decide(member, "read", platform("organization", None), resolver).decision
        is DecisionEffect.ALLOW
    )


def test_business_domain_is_never_granted_by_membership() -> None:
    business, version = uuid4(), uuid4()
    resource = ResourceFacts(
        "business_capability",
        PermissionDomain.BUSINESS,
        uuid4(),
        "TEST",
        business_id=business,
        business_version_id=version,
    )
    result = decide(principal(T1), "query", resource, FakeResolver({business: T1}))
    assert (result.decision, result.decision_code) == (DecisionEffect.ALLOW, "tenant_capability")
    other = replace(resource, resource_type="business_attachment", id=uuid4())
    unrelated = decide(principal(T1), "read", other, FakeResolver({business: T1}))
    assert (unrelated.decision, unrelated.decision_code) == (
        DecisionEffect.DENY,
        "no_matching_allow",
    )
    mismatched = decide(principal(T1), "query", resource, FakeResolver({business: T2}))
    assert mismatched.decision_code == "tenant_mismatch"


def test_explicit_deny_beats_the_member_grant() -> None:
    asset = uuid4()
    member = principal(T1, roles=(ROLE,))
    result = decide(
        member,
        "read",
        platform("knowledge_asset", asset),
        FakeResolver({asset: T1}),
        (policy("knowledge_asset", "read", DecisionEffect.DENY),),
    )
    assert (result.decision, result.decision_code) == (DecisionEffect.DENY, "explicit_deny")


def test_person_read_requires_a_shared_tenant() -> None:
    mine, shared, stranger, loner = uuid4(), uuid4(), uuid4(), uuid4()
    me = principal(T1)
    resolver = FakeResolver({}, {shared: (T1, T2), stranger: (T3,)})
    assert (
        decide(me, "read", platform("platform_user", me.subject.id), resolver).decision
        is DecisionEffect.ALLOW
    )
    assert (
        decide(me, "read", platform("platform_user", shared), resolver).decision
        is DecisionEffect.ALLOW
    )
    assert (
        decide(me, "read", platform("platform_user", stranger), resolver).decision_code
        == "tenant_mismatch"
    )
    assert (
        decide(me, "read", platform("platform_user", loner), resolver).decision_code
        == "tenant_mismatch"
    )
    assert mine


def test_view_filter_prefers_the_selected_tenant() -> None:
    assert view_filter() is None
    with tenant_view(TenantView(frozenset({T1, T2}), None)):
        assert view_filter() == frozenset({T1, T2})
    with tenant_view(TenantView(frozenset({T1, T2}), T2)):
        assert view_filter() == frozenset({T2})
    with tenant_view(TenantView(None, None)):
        assert view_filter() is None


@pytest.mark.parametrize("header", ["not-a-uuid", str(T3)])
def test_tenant_header_validation_rejects_malformed_and_foreign(header: str) -> None:
    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.authorization.errors import TenantNotAllowedError

    class Service:
        tenants_enforced = True

        def holds_all_tenants(self, *_: object) -> bool:
            return False

    class Directory:
        def agent_tenant(self, _agent: UUID) -> UUID | None:
            return None

        def tenant_names(self, _ids: object) -> list[tuple[UUID, str]]:
            return []

        def principal(self, _subject: Subject) -> PrincipalFacts:
            return principal(T1)

    class Repository:
        def policy_snapshot(self):  # type: ignore[no-untyped-def]
            class Snapshot:
                policies = ()
                version = 1

            return Snapshot()

    app = AccessApplication.__new__(AccessApplication)
    app.authorization, app.directory, app.repository, app.environment = (
        Service(),
        Directory(),
        Repository(),
        "TEST",
    )  # type: ignore[assignment]
    app._snapshot = lambda: Repository().policy_snapshot()  # type: ignore[method-assign]
    with pytest.raises(TenantNotAllowedError):
        app._tenant_view(Subject(uuid4(), SubjectKind.HUMAN), header)
    view = app._tenant_view(Subject(uuid4(), SubjectKind.HUMAN), str(T1))
    assert view is not None and view.selected == T1 and view.allowed == frozenset({T1})


def test_middleware_maps_a_foreign_tenant_header_to_403() -> None:
    import asyncio
    import json
    from contextlib import contextmanager

    from agent_platform_api.authorization.errors import TenantNotAllowedError
    from agent_platform_api.authorization.http import AccessMiddleware

    seen: list[str | None] = []

    class Access:
        @contextmanager
        def authenticated(self, token: str, tenant: str | None = None):  # type: ignore[no-untyped-def]
            seen.append(tenant)
            raise TenantNotAllowedError()
            yield

    async def downstream(scope, receive, send):  # type: ignore[no-untyped-def]
        raise AssertionError("must not reach the application")

    messages: list[dict[str, object]] = []

    async def send(message):  # type: ignore[no-untyped-def]
        messages.append(message)

    async def receive():  # type: ignore[no-untyped-def]
        return {"type": "http.request", "body": b"", "more_body": False}

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/v1/businesses",
        "raw_path": b"/v1/businesses",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"authorization", b"Bearer token"), (b"x-tenant-id", str(T3).encode())],
    }
    asyncio.run(AccessMiddleware(downstream, Access())(scope, receive, send))  # type: ignore[arg-type]
    start = next(m for m in messages if m["type"] == "http.response.start")
    body = next(m for m in messages if m["type"] == "http.response.body")
    assert start["status"] == 403 and json.loads(body["body"])["code"] == "tenant_not_allowed"  # type: ignore[arg-type]
    assert seen == [str(T3)]


def test_directory_tenant_ids_use_only_active_enabled_current_memberships() -> None:
    from datetime import UTC, datetime, timedelta

    from agent_platform_api.authorization.domain import MembershipFacts
    from agent_platform_api.persistence.access_facts import _tenant_ids

    now = datetime.now(UTC)
    unit = uuid4()
    rows = [
        MembershipFacts(T2, unit, (unit,)),
        MembershipFacts(T1, unit, (unit,)),
        MembershipFacts(T1, unit, (unit,)),
        MembershipFacts(T3, unit, (unit,), enabled=False),
        MembershipFacts(uuid4(), unit, (unit,), active=False),
        MembershipFacts(uuid4(), unit, (unit,), effective_to=now - timedelta(days=1)),
        MembershipFacts(uuid4(), unit, (unit,), effective_from=now + timedelta(days=1)),
    ]
    assert _tenant_ids(rows, now) == tuple(sorted({T1, T2}))


def _entry_service(agent_tenant: UUID | None, enforced: bool = True, admin: bool = False):  # type: ignore[no-untyped-def]
    from types import SimpleNamespace

    from agent_platform_api.agent.entry import AgentEntryService

    authorization = SimpleNamespace(
        tenants_enforced=enforced, holds_all_tenants=lambda *_args: admin
    )
    directory = SimpleNamespace(agent_tenant=lambda _agent: agent_tenant)
    repository = SimpleNamespace(policy_snapshot=lambda: SimpleNamespace(policies=()))
    authority = SimpleNamespace(
        authorization=authorization, directory=directory, repository=repository
    )
    service = AgentEntryService.__new__(AgentEntryService)
    service.administration = SimpleNamespace(authority=authority)  # type: ignore[assignment]
    return service


def test_agent_entry_requires_the_agents_tenant_and_fails_closed() -> None:
    from types import SimpleNamespace

    from agent_platform_api.authorization.errors import AccessDeniedError

    config = SimpleNamespace(agent_id=uuid4(), environment="TEST")
    member = principal(T1)
    _entry_service(T1)._require_tenant(config, member)  # type: ignore[arg-type]
    with pytest.raises(AccessDeniedError):
        _entry_service(T2)._require_tenant(config, member)  # type: ignore[arg-type]
    with pytest.raises(AccessDeniedError):
        _entry_service(None)._require_tenant(config, member)  # type: ignore[arg-type]
    _entry_service(T2, admin=True)._require_tenant(config, member)  # type: ignore[arg-type]
    _entry_service(None, enforced=False)._require_tenant(config, member)  # type: ignore[arg-type]
