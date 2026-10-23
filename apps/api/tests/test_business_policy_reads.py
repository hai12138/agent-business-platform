from dataclasses import replace
from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from test_business_policy_application import create_request
from test_business_policy_authorized_replay import facts, prepare
from test_business_policy_schema import BUSINESS, OTHER, POLICY, ROLE

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.domain import DecisionEffect
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.policy_commands import RevisePolicy
from agent_platform_api.business.policy_pages import Window
from agent_platform_api.business.policy_reads import BusinessPolicyReads
from agent_platform_api.business.policy_write import PolicyWriteError
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.domain import RoleStatus
from agent_platform_api.role.service import BusinessRoleService

pytestmark = pytest.mark.integration


def read(f, method, *args, token="writer", **kwargs):
    with f.access.authenticated(token):
        return getattr(BusinessPolicyReads(f.pg.dsn, f.access), method)(*args, **kwargs)


def test_retained_history_current_head_and_disabled_roles(secured_policy):  # noqa: F811
    f, body = secured_policy, create_request(secured_policy)
    original = read(f, "detail", BUSINESS, POLICY)
    f.service.command("writer", BUSINESS, "revise", RevisePolicy(**{
        **body.model_dump(), "expected_etag": 1, "idempotency_key": uuid4()}), POLICY)
    BusinessRoleService(PostgresBusinessRoleRepository(f.pg.dsn)).set_role_status(
        ROLE, RoleStatus.DISABLED)
    before = facts(f)
    detail = read(f, "detail", BUSINESS, POLICY, 1)
    assert detail.selected == original.selected and detail.head.current_version == 2
    assert not detail.head.enabled
    assert [v.version for v in read(f, "versions", BUSINESS, POLICY, Window()).items] == [2, 1]
    listing = read(f, "list", BUSINESS, Window(), "  " + body.definition.name + "  ")
    assert listing.items[0].head == detail.head
    assert facts(f) == before


def test_role_read_filter_precedes_offset_and_preserves_old_references(secured_policy):  # noqa: F811
    f, body = secured_policy, create_request(secured_policy)
    roles = BusinessRoleService(PostgresBusinessRoleRepository(f.pg.dsn))
    role = roles.create_role(code="policy-second", name="（虚构）另一个角色")
    role_grant = replace(next(p for p in f.grants if p.resource_type == "business_role"),
                         id=uuid4(), resource_ids=(role.id,))
    replace_grants(f, (*f.grants, role_grant))
    for etag in (1, 2):
        value = body.definition.model_dump(exclude_none=True)
        if etag == 1:
            value["any_of_roles"] = [
                {"resource_id": role.id, "version": role.updated_at.isoformat()}]
        f.service.command("writer", BUSINESS, "revise", RevisePolicy(expected_etag=etag,
            idempotency_key=uuid4(), definition=value), POLICY)
    replace_grants(f, f.grants)
    before = facts(f)
    first = read(f, "versions", BUSINESS, POLICY, Window(limit=1))
    second = read(f, "versions", BUSINESS, POLICY, Window(limit=1, offset=first.next_offset))
    assert [v.version for v in first.items] == [3] and first.next_offset == 1
    assert [v.version for v in second.items] == [1] and second.next_offset is None
    with pytest.raises(AccessDeniedError):
        read(f, "detail", BUSINESS, POLICY, 2)
    assert str(role.id) not in first.model_dump_json() + second.model_dump_json()
    assert facts(f) == before


@pytest.mark.parametrize("missing", ["management", "business", "deny", "all"])
def test_current_read_intersection_before_any_data(secured_policy, missing):  # noqa: F811
    f = secured_policy
    if missing == "deny":
        p = next(p for p in f.grants if p.resource_type == "business_policy_management")
        policies = (*f.grants, replace(p, effect=DecisionEffect.DENY))
    else:
        kind = {"management": "business_policy_management", "business": "business_definition",
                "all": None}[missing]
        policies = [p for p in f.grants if p.resource_type != kind] if kind else []
    replace_grants(f, policies)
    before = facts(f)
    for method, args in [("list", (Window(),)), ("detail", (POLICY,)),
                         ("versions", (POLICY, Window())), ("receipt", (uuid4(),))]:
        with pytest.raises(AccessDeniedError):
            read(f, method, BUSINESS, *args)
    assert facts(f) == before
    assert f.store.list_audits()[-1].decision == DecisionEffect.DENY


@pytest.mark.parametrize("op", ["create", "revise", "enable", "disable"])
def test_receipt_original_actor_parent_and_current_mutation(secured_policy, op):  # noqa: F811
    f = secured_policy
    body, target = prepare(f, op)
    result = f.service.command("writer", BUSINESS, op, body, target).receipt
    assert read(f, "receipt", BUSINESS, body.idempotency_key) == result
    with pytest.raises(PolicyWriteError, match="^policy_not_found$"):
        read(f, "receipt", BUSINESS, body.idempotency_key, token="other")
    action = "update" if op == "revise" else op
    replace_grants(f, [p for p in f.grants if not (
        p.resource_type == "business_policy_management" and p.action == action)])
    before = facts(f)
    with pytest.raises(AccessDeniedError):
        read(f, "receipt", BUSINESS, body.idempotency_key)
    assert facts(f) == before


def test_authorized_wrong_parent_and_missing_are_identical_no_auth_context_denied(secured_policy):  # noqa: F811
    f = secured_policy
    with psycopg.connect(f.pg.dsn) as c:
        c.execute("INSERT INTO platform_business.businesses(id,owner_id) VALUES (%s,%s)",
                  (OTHER, f.other.id))
    replace_grants(f, [replace(p, resource_ids=(BUSINESS, OTHER))
        if p.resource_type in ("business_policy_management", "business_definition") else p
        for p in f.grants])
    for parent, policy in ((OTHER, POLICY), (BUSINESS, uuid4())):
        with pytest.raises(PolicyWriteError, match="^policy_not_found$"):
            read(f, "detail", parent, policy)
    assert read(f, "list", OTHER, Window()).items == ()
    with pytest.raises(AuthenticationError):
        BusinessPolicyReads(f.pg.dsn, f.access).list(BUSINESS, Window())
    with pytest.raises(PolicyWriteError, match="^policy_request_invalid$"):
        read(f, "list", BUSINESS, Window(), "x" * 161)
