"""Formal default-off application opted in on an owned PG; only IdP is synthetic."""

from dataclasses import replace
from uuid import uuid4

import pytest
from business_fixtures import structurally_ready_blueprint
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from test_access_http import access_request, bearer
from test_business_policy_application import create_request
from test_business_policy_schema import USER

from agent_platform_api import main
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.business.policy_commands import SetPolicyState


@pytest.fixture
def runtime_policy(secured_policy, monkeypatch):  # noqa: F811
    f = secured_policy
    dsn = f.pg.dsn
    with monkeypatch.context() as environment:
        environment.setenv("PLATFORM_DATABASE_URL", dsn)
        environment.setattr(main, "read_bootstrap_configuration_from_environment", lambda: None)
        f.app = main.create_app(
            access_application=f.access,
            business_policy_management_enabled=True,
            business_policy_runtime_enabled=True,
        )
    f.model = f.app.state.modeling_service
    assert f.model.policy_authoring is not None
    f.guard = f.model.policy_authoring
    f.business = f.model.create(
        Blueprint.model_validate(
            {
                **structurally_ready_blueprint("（虚构）后端闭环").model_dump(),
                "schema_version": "4",
                "runtime_definition": {},
            }
        ),
        actor_id=USER,
        trace_id=uuid4(),
    ).id
    f.grants = tuple(
        replace(p, resource_ids=(f.business,))
        if p.resource_type in ("business_definition", "business_policy_management")
        else p
        for p in f.grants
    )
    grant = next(p for p in f.grants if p.resource_type == "business_definition")
    f.grants += tuple(
        replace(grant, id=uuid4(), action=a) for a in ("propose", "confirm", "bind", "freeze")
    )
    replace_grants(f, f.grants)
    result = f.service.command("writer", f.business, "create", create_request(f))
    f.policy = result.receipt.policy_id
    f.service.command(
        "writer",
        f.business,
        "enable",
        SetPolicyState(expected_etag=1, idempotency_key=uuid4(), confirmed=True),
        f.policy,
    )
    f.cap = dict(
        id=str(uuid4()),
        version="1",
        name="（虚构）查询",
        kind="Query",
        semantics="read",
        side_effects="none",
        intent="sync",
        authorization=dict(resource_id=str(f.policy), version="1"),
    )
    return f


def call(f, suffix, body=None, expected=200, method="POST"):
    status, value = access_request(
        f.app, method, f"/v1/businesses/{f.business}{suffix}", body, bearer("writer")
    )
    assert status == expected, (status, value)
    return value


def confirm_capability(f):
    proposal = call(
        f,
        "/proposals",
        dict(
            expected_revision=f.model.get(f.business).revision,
            interview=dict(
                statement="（虚构）精确策略",
                operations=[dict(kind="set_capabilities", value=[f.cap])],
            ),
        ),
        201,
    )
    return call(
        f, f"/proposals/{proposal['id']}/confirm", dict(expected_revision=proposal["base_revision"])
    )


def freeze(f):
    return call(f, "/versions", dict(expected_revision=f.model.get(f.business).revision), 201)


def workflow_policy(f):
    """Three explicit constraints and zero business grants, through existing authoring APIs."""
    from runtime_fixtures import freeze_human_workflow
    from test_business_policy_schema import ROLE

    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.business.policy_commands import CreatePolicy
    from agent_platform_api.business.policy_definition import PolicyDefinition
    from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
    from agent_platform_api.role.service import BusinessRoleService

    def configure(data, role):
        data["runtime_definition"]["human_tasks"][0]["actions"][0]["action"] = "approve"

    original, reviewer = freeze_human_workflow(f.pg.dsn, USER, f.other.id, configure=configure)
    old_business = f.business
    f.business = original.business_id
    f.business_roles = BusinessRoleService(PostgresBusinessRoleRepository(f.pg.dsn))
    f.applicant_role, f.reviewer_role = ROLE, reviewer
    f.applicant_assignment = f.business_roles.assign_user(ROLE, USER)
    f.reviewer_assignment = f.business_roles.assign_user(reviewer, f.other.id)
    f.grants = tuple(
        replace(p, resource_ids=(f.business,)) if p.resource_ids == (old_business,) else p
        for p in f.grants
    )
    role_grant = next(p for p in f.grants if p.resource_type == "business_role")
    f.grants += (replace(role_grant, id=uuid4(), resource_ids=(reviewer,)),)
    replace_grants(f, f.grants)
    draft = f.model.get(f.business)
    f.model.save(
        f.business,
        draft.revision,
        Blueprint.model_validate(
            {**draft.blueprint.model_dump(mode="json"), "schema_version": "4"}
        ),
        actor_id=USER,
        trace_id=uuid4(),
    )
    f.caps, f.policy_ids = {}, {}
    for operation, role, scope in (
        ("start", ROLE, "all"),
        ("approve", reviewer, "self_owned"),
        ("query", ROLE, "self_owned"),
    ):
        version = f.business_roles.get_role(role).updated_at.isoformat()
        kind = "Query" if operation == "query" else "Action"
        definition = dict(
            name="（虚构）" + operation,
            resource_type="business_capability",
            action=kind.lower(),
            scope=scope,
            resource_ids=[],
            any_of_roles=[dict(resource_id=str(role), version=version)],
        )
        if kind == "Action":
            definition["workflow_operation"] = operation
        created = f.service.command(
            "writer",
            f.business,
            "create",
            CreatePolicy(
                expected_etag=0,
                idempotency_key=uuid4(),
                definition=PolicyDefinition.model_validate(definition),
            ),
        )
        identifier = created.receipt.policy_id
        f.service.command(
            "writer",
            f.business,
            "enable",
            SetPolicyState(expected_etag=1, idempotency_key=uuid4(), confirmed=True),
            identifier,
        )
        f.policy_ids[operation] = identifier
        f.caps[operation] = dict(
            id=str(uuid4()),
            version="1",
            name="（虚构）" + operation,
            kind=kind,
            semantics="explicit test",
            side_effects="read" if kind == "Query" else "workflow",
            intent="sync" if kind == "Query" else "async",
            authorization=dict(resource_id=str(identifier), version="1"),
            input_fields=[] if kind == "Query" else [str(original.blueprint.fields[0].id)],
        )
    proposal = call(
        f,
        "/proposals",
        dict(
            expected_revision=f.model.get(f.business).revision,
            interview=dict(
                statement="（虚构）明确选择三个执行策略",
                operations=[dict(kind="set_capabilities", value=list(f.caps.values()))],
            ),
        ),
        201,
    )
    call(
        f, f"/proposals/{proposal['id']}/confirm", dict(expected_revision=proposal["base_revision"])
    )
    from uuid import UUID

    f.version = f.model.version(f.business, UUID(freeze(f)["id"]))
    f.applicant, f.reviewer, f.outsider = (
        Subject(uid, SubjectKind.HUMAN) for uid in (USER, f.other.id, f.admin.id)
    )
    f.services = f.app.state.publication_services
    f.runtime = f.services.actions.runtime
    f.runtime_service = __import__(
        "agent_platform_api.runtime.service", fromlist=["RuntimeService"]
    ).RuntimeService(f.runtime, f.model.repository)
    return f


def workflow_grants(f):
    """Independent security configuration: exact Business/version, no management inheritance."""
    from agent_platform_api.authorization.domain import (
        DataScope,
        DecisionEffect,
        PermissionDomain,
        PermissionPolicy,
    )

    publisher = next(p for p in f.grants if p.resource_type == "business_definition")
    f.runtime_platform_grants = tuple(
        replace(publisher, id=uuid4(), resource_type=kind, action=action, resource_ids=(target,))
        for kind, action, target in (
            ("workflow_deployment", "deploy", f.business),
            ("business_publication", "test", f.version.id),
            ("business_publication", "publish", f.version.id),
        )
    )
    replace_grants(f, f.runtime_platform_grants)
    f.live_grants = {}
    for role, entries in (
        (
            f.applicant_role,
            (
                ("business_capability", "action", DataScope.ALL),
                ("business_capability", "query", DataScope.SELF_OWNED),
                ("business_resource", "execute", DataScope.SELF_OWNED),
                ("business_resource", "read", DataScope.SELF_OWNED),
            ),
        ),
        (
            f.reviewer_role,
            (
                ("business_capability", "action", DataScope.SELF_OWNED),
                ("human_task", "approve", DataScope.SELF_OWNED),
                ("human_task", "read", DataScope.SELF_OWNED),
                ("business_resource", "read", DataScope.ALL),
            ),
        ),
    ):
        policies = tuple(
            PermissionPolicy(
                uuid4(),
                role,
                PermissionDomain.BUSINESS,
                action,
                kind,
                DecisionEffect.ALLOW,
                scope,
                "TEST",
                (),
                f.business,
                f.version.id,
            )
            for kind, action, scope in entries
        )
        f.live_grants[role] = policies
        f.store.replace_role_policies(
            PermissionDomain.BUSINESS,
            role,
            policies,
            expected_version=f.store.policy_snapshot().version,
            actor_id=f.admin.id,
        )
