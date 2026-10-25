"""Exact frozen constraints intersect live grants; all facts in an owned PostgreSQL."""

from dataclasses import replace
from uuid import UUID, uuid4

import psycopg
import pytest
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from business_policy_runtime_fixtures import (  # noqa: F401
    confirm_capability,
    freeze,
    runtime_policy,
)
from test_business_policy_application import create_request
from test_business_policy_schema import ROLE, USER

from agent_platform_api.agent.publication import CapabilityMapping
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.policy_commands import RevisePolicy, SetPolicyState
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.service import BusinessRoleService

pytestmark = pytest.mark.integration


def ready(f):
    confirm_capability(f)
    f.version = f.model.version(f.business, UUID(freeze(f)["id"]))
    f.capability = f.version.blueprint.capabilities[0]
    f.roles = BusinessRoleService(PostgresBusinessRoleRepository(f.pg.dsn))
    f.role_assignment = f.roles.assign_user(ROLE, USER)
    f.subject = Subject(USER, SubjectKind.HUMAN)
    f.authority = f.app.state.publication_services.testing.authorization
    f.resource = ResourceFacts(
        "business_capability",
        PermissionDomain.BUSINESS,
        f.capability.id,
        environment="TEST",
        business_id=f.business,
        business_version_id=f.version.id,
    )
    return f


def grant(f, *, effect=DecisionEffect.ALLOW):
    f.live_grant = PermissionPolicy(
        uuid4(),
        ROLE,
        PermissionDomain.BUSINESS,
        "query",
        "business_capability",
        effect,
        DataScope.ALL,
        "TEST",
        (),
        f.business,
        f.version.id,
    )
    f.store.replace_role_policies(
        PermissionDomain.BUSINESS,
        ROLE,
        (f.live_grant,),
        expected_version=f.store.policy_snapshot().version,
        actor_id=f.admin.id,
    )


def authorize(f):
    return f.authority.require(f.subject, f.capability, f.resource, uuid4())


def audits(f):
    with psycopg.connect(f.pg.dsn) as c:
        return c.execute(
            "SELECT definition_version,head_etag,authority_version,decision,"
            "transaction_rolled_back FROM platform_business_policy.runtime_audit "
            "ORDER BY observed_at"
        ).fetchall()


def test_policy_definition_never_grants_and_current_deny_wins(runtime_policy):  # noqa: F811
    f = ready(runtime_policy)
    with pytest.raises(AccessDeniedError):
        authorize(f)
    assert audits(f)[-1][3] == "deny"
    grant(f)
    assert authorize(f).allowed
    grant(f, effect=DecisionEffect.DENY)
    with pytest.raises(AccessDeniedError):
        authorize(f)
    assert audits(f)[-1][3] == "deny"


def test_frozen_v1_survives_revision_no_management_read_and_disable_audits(runtime_policy):  # noqa: F811
    f = ready(runtime_policy)
    grant(f)
    f.service.command(
        "writer",
        f.business,
        "revise",
        RevisePolicy(
            expected_etag=2, idempotency_key=uuid4(), definition=create_request(f).definition
        ),
        f.policy,
    )
    prior = f.grants
    replace_grants(f, [])
    assert authorize(f).allowed
    assert audits(f)[-1][:2] == (1, 3)
    replace_grants(f, prior)
    f.service.command(
        "writer",
        f.business,
        "disable",
        SetPolicyState(expected_etag=3, idempotency_key=uuid4(), confirmed=True),
        f.policy,
    )
    with pytest.raises(AccessDeniedError), platform_connection(f.pg.dsn):
        authorize(f)
    assert audits(f)[-1][:2] == (1, 4)
    assert audits(f)[-1][3:] == ("deny", True)
    assert f.model.version(f.business, f.version.id) == f.version


def test_candidate_uses_frozen_version_not_current_management_catalog(runtime_policy):  # noqa: F811
    f = ready(runtime_policy)
    publisher = replace(
        f.grants[0],
        id=uuid4(),
        resource_type="business_publication",
        action="test",
        resource_ids=(f.version.id,),
    )
    replace_grants(f, [publisher])
    mapping = CapabilityMapping(
        business_id=f.business,
        business_version_id=f.version.id,
        capability_id=f.capability.id,
        operation="instances",
    )
    candidate = f.app.state.publication_services.publications.prepare(
        mapping, subject=f.subject, trace_id=uuid4()
    )
    assert candidate.declaration == f.capability
    with psycopg.connect(f.pg.dsn) as c:
        value = c.execute(
            "SELECT payload->'declaration' FROM platform_publication.candidates WHERE id=%s",
            (candidate.id,),
        ).fetchone()[0]
    assert "authorization" in value and "authorization_requirement" not in value
