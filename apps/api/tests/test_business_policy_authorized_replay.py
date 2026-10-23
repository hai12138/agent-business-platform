"""Real owned PG current-authority, complete request binding and single-effect qualification."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from threading import Barrier
from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from test_business_policy_application import create_request
from test_business_policy_schema import BUSINESS, ROLE, USER
from test_business_policy_write_failures import snapshot

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.domain import DecisionEffect
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.policy_commands import RevisePolicy, SetPolicyState
from agent_platform_api.business.policy_write import PolicyWriteError
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.domain import RoleStatus

pytestmark = pytest.mark.integration
OPS = ("create", "revise", "enable", "disable")


def prepare(f, op):
    body = create_request(f)
    if op == "create":
        return body, None
    first = f.service.command("writer", BUSINESS, "create", body)
    target = first.receipt.policy_id
    if op == "revise":
        return RevisePolicy(**{**body.model_dump(), "expected_etag": 1,
                               "idempotency_key": uuid4()}), target
    state = SetPolicyState(expected_etag=1, idempotency_key=uuid4(), confirmed=True)
    if op == "disable":
        f.service.command("writer", BUSINESS, "enable", state, target)
        state = SetPolicyState(expected_etag=2, idempotency_key=uuid4(), confirmed=True)
    return state, target


def facts(f):
    with psycopg.connect(f.pg.dsn) as c:
        return snapshot(c)


@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("missing", ["read", "action", "business_read", "business_update", "deny"])
def test_each_replay_and_receipt_rechecks_current_intersections(secured_policy, op, missing):  # noqa: F811
    f = secured_policy
    body, target = prepare(f, op)
    f.service.command("writer", BUSINESS, op, body, target)
    action = "update" if op == "revise" else op
    kind, denied = ("business_definition", missing[9:]) if missing.startswith("business_") else (
        "business_policy_management", "read" if missing == "read" else action)
    selected = next(p for p in f.grants if (p.resource_type, p.action) == (kind, denied))
    policies = ([*f.grants, replace(selected, effect=DecisionEffect.DENY)] if missing == "deny"
                else [p for p in f.grants if p != selected])
    replace_grants(f, policies)
    before = facts(f)
    for call in (lambda: f.service.command("writer", BUSINESS, op, body, target),
                 lambda: f.service.receipt("writer", BUSINESS, body.idempotency_key)):
        with pytest.raises(AccessDeniedError):
            call()
        assert facts(f) == before


@pytest.mark.parametrize("changed", ["human", "binding", "assignment", "role"])
def test_current_identity_and_role_facts_are_not_cached(secured_policy, changed):  # noqa: F811
    f = secured_policy
    body, target = prepare(f, "create")
    f.service.command("writer", BUSINESS, "create", body)
    if changed == "human":
        f.identities.set_platform_user_status(USER, LifecycleStatus.DISABLED)
    elif changed == "binding":
        f.identities.unbind_identity(f.bindings["writer"].id)
    elif changed == "assignment":
        f.roles.revoke_assignment(f.role.id, f.assignment.id)
    else:
        f.roles.set_role_status(f.role.id, RoleStatus.DISABLED)
    before = facts(f)
    for call in (lambda: f.service.command("writer", BUSINESS, "create", body),
                 lambda: f.service.receipt("writer", BUSINESS, body.idempotency_key)):
        with pytest.raises((AuthenticationError, AccessDeniedError)):
            call()
    assert facts(f) == before


@pytest.mark.parametrize("op", OPS)
def test_changed_request_operation_or_target_cannot_reuse_key(secured_policy, op):  # noqa: F811
    f = secured_policy
    body, target = prepare(f, op)
    result = f.service.command("writer", BUSINESS, op, body, target)
    changed = body.model_dump()
    if op in ("create", "revise"):
        changed["definition"]["name"] += " changed"
    else:
        changed["expected_etag"] += 1
    variants = [(op, type(body).model_validate(changed), target)]
    if target is not None:
        variants.append((op, body, uuid4()))
    if op == "revise":
        variants.append((op, RevisePolicy(**{**body.model_dump(),
            "expected_etag": body.expected_etag + 1}), target))
    cross = SetPolicyState(expected_etag=result.receipt.head_etag,
                           idempotency_key=body.idempotency_key, confirmed=True)
    variants.append(("disable" if op != "disable" else "enable", cross, result.receipt.policy_id))
    before = facts(f)
    for operation, request, identity in variants:
        with pytest.raises(PolicyWriteError, match="^policy_idempotency_conflict$"):
            f.service.command("writer", BUSINESS, operation, request, identity)
    for token, business in (("other", BUSINESS), ("writer", uuid4())):
        if business == BUSINESS:
            assert f.service.receipt(token, business, body.idempotency_key) is None
        else:
            with pytest.raises(AccessDeniedError):
                f.service.receipt(token, business, body.idempotency_key)
    assert facts(f) == before


def test_old_replay_never_revalidates_roles_or_reenables(secured_policy):  # noqa: F811
    f = secured_policy
    body, target = prepare(f, "enable")
    original = f.service.command("writer", BUSINESS, "enable", body, target)
    PostgresBusinessRoleRepository(f.pg.dsn).set_role_status(ROLE, RoleStatus.DISABLED)
    replace_grants(f, [p for p in f.grants if p.resource_type != "business_role"])
    closed = f.service.command("writer", BUSINESS, "disable",
        SetPolicyState(expected_etag=2, idempotency_key=uuid4(), confirmed=True), target)
    before = facts(f)
    assert f.service.command("writer", BUSINESS, "enable", body, target) == original
    assert f.service.receipt("writer", BUSINESS, body.idempotency_key) == original
    assert not closed.receipt.enabled and facts(f) == before


@pytest.mark.parametrize("op", OPS)
@pytest.mark.parametrize("same_key", [True, False])
def test_concurrent_authorized_commands_have_one_effect_per_key(secured_policy, op, same_key):  # noqa: F811
    f = secured_policy
    body, target = prepare(f, op)
    other = body if same_key else type(body).model_validate(
        {**body.model_dump(), "idempotency_key": uuid4()})
    start = Barrier(2)
    before = len(facts(f)[3])

    def run(request):
        start.wait(timeout=10)
        try:
            return f.service.command("writer", BUSINESS, op, request, target)
        except PolicyWriteError as error:
            return str(error)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run, (body, other)))
    if same_key:
        assert results[0] == results[1] and not isinstance(results[0], str)
    elif op == "create":
        assert all(not isinstance(value, str) for value in results) and results[0] != results[1]
    else:
        assert results.count("policy_etag_conflict") == 1
    added = 2 if op == "create" and not same_key else 1
    assert len(facts(f)[3]) == before + added


def test_same_key_different_actor_is_a_separate_command(secured_policy):  # noqa: F811
    f, body = secured_policy, create_request(secured_policy)
    first = f.service.command("writer", BUSINESS, "create", body)
    other = f.service.command("other", BUSINESS, "create", body)
    assert other.command_id != first.command_id
    assert other.receipt.policy_id != first.receipt.policy_id
    assert other.receipt.actor_id == f.other.id and first.receipt.actor_id == USER
    assert f.service.receipt("writer", BUSINESS, body.idempotency_key) == first
    assert f.service.receipt("other", BUSINESS, body.idempotency_key) == other


@pytest.mark.parametrize("op", ["revise", "enable"])
def test_new_commands_need_current_role_read(secured_policy, op):  # noqa: F811
    f = secured_policy
    body, target = prepare(f, op)
    replace_grants(f, [p for p in f.grants if p.resource_type != "business_role"])
    before = facts(f)
    with pytest.raises(AccessDeniedError):
        f.service.command("writer", BUSINESS, op, body, target)
    assert facts(f) == before
