"""A9 qualification through formal composition; no operator DB or relaxed SQL guards."""
from dataclasses import replace
from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from test_business_policy_application import create_request
from test_business_policy_authorized_replay import facts, prepare
from test_business_policy_composition import formal_app
from test_business_policy_http import ROOT
from test_business_policy_http_security import error
from test_business_policy_http_writes import post
from test_business_policy_schema import BUSINESS, OTHER, ROLE, USER
from test_security_directory_http import response

from agent_platform_api.authorization.domain import DecisionEffect
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.domain import RoleStatus

pytestmark = pytest.mark.integration
OPS = ("create", "revise", "enable", "disable")


def request_for(f, operation):
    body, target = prepare(f, operation)
    path = ROOT if target is None else ROOT + f"/{target}/" + (
        "revisions" if operation == "revise" else operation)
    return path, body.model_dump(mode="json", exclude_none=True)


@pytest.mark.parametrize("change", ["management-read", "mutations", "business-read",
    "business-update", "deny", "human", "binding", "assignment", "role"])
def test_all_posts_recheck_authority_for_replay_and_new_keys(secured_policy, monkeypatch, change):  # noqa: F811
    f = secured_policy
    app = formal_app(f, monkeypatch)
    requests = [request_for(f, op) for op in OPS]
    for path, body in requests:
        assert post(app, path, body)[0] in (200, 201)
    if change in ("management-read", "business-read", "business-update", "mutations", "deny"):
        kind = ("business_definition" if change.startswith("business")
                else "business_policy_management")
        action = "update" if change == "business-update" else "read"
        grant = next(p for p in f.grants if p.resource_type == kind and p.action == action)
        policies = [p for p in f.grants if p != grant]
        if change == "mutations":
            policies = [p for p in f.grants if p.resource_type != kind or p.action == "read"]
        if change == "deny":
            policies = [*f.grants, replace(grant, effect=DecisionEffect.DENY)]
        replace_grants(f, policies)
    elif change == "human":
        f.identities.set_platform_user_status(USER, LifecycleStatus.DISABLED)
    elif change == "binding":
        f.identities.unbind_identity(f.bindings["writer"].id)
    elif change == "assignment":
        f.roles.revoke_assignment(f.role.id, f.assignment.id)
    else:
        f.roles.set_role_status(f.role.id, RoleStatus.DISABLED)
    before = facts(f)
    status = 401 if change in ("human", "binding") else 403
    for path, body in requests:
        for request in (body, {**body, "idempotency_key": str(uuid4())}):
            error(post(app, path, request), status,
                  "authentication_required" if status == 401 else "policy_access_denied")
    assert facts(f) == before


def test_children_are_parent_qualified_before_mutation(secured_policy, monkeypatch):  # noqa: F811
    f = secured_policy
    requests = [request_for(f, op) for op in OPS[1:]]
    with psycopg.connect(f.pg.dsn) as c:
        c.execute("INSERT INTO platform_business.businesses(id,owner_id) VALUES (%s,%s)",
                  (OTHER, f.other.id))
    app = formal_app(f, monkeypatch)
    for path, body in requests:
        error(post(app, path.replace(str(BUSINESS), str(OTHER)), body), 403, "policy_access_denied")
    replace_grants(f, [replace(p, resource_ids=(BUSINESS, OTHER)) if p.resource_type in (
        "business_definition", "business_policy_management") else p for p in f.grants])
    before = facts(f)
    for path, body in requests:
        wrong = path.replace(str(BUSINESS), str(OTHER))
        absent = ROOT + f"/{uuid4()}/" + path.rsplit("/", 1)[1]
        assert error(post(app, wrong, body), 404, "policy_not_found") == error(
            post(app, absent, body), 404, "policy_not_found")
    assert facts(f) == before


@pytest.mark.parametrize("operation", OPS[1:])
def test_revision_and_state_dtos_are_strict(secured_policy, monkeypatch, operation):  # noqa: F811
    f = secured_policy
    path, body = request_for(f, operation)
    app, before = formal_app(f, monkeypatch), facts(f)
    invalid = [{**body, "expected_etag": v} for v in (True, False, "1", 1.0, 0, -1)]
    invalid += [{**body, key: "private-failure-detail"} for key in (
        "actor_id", "roles", "owner", "authority_version", "trace_id", "environment", "enabled")]
    if operation != "revise":
        invalid += [{**body, "confirmed": v} for v in (False, 1, "true", None)]
        invalid.append({k: v for k, v in body.items() if k != "confirmed"})
    for request in invalid:
        error(post(app, path, request), 422, "policy_request_invalid")
    error(post(app, path + "?roles=hidden", body), 422, "policy_request_invalid")
    error(post(app, path.replace(path.split("/")[-2], "invalid"), body),
          422, "policy_request_invalid")
    assert facts(f) == before


@pytest.mark.parametrize("operation,stage", [
    (op, stage) for op in OPS for stage in ("head", "command_receipts", "audit", "outbox", "commit")
] + [(op, "versions") for op in ("create", "revise")])
def test_sql_and_owner_commit_failures_release_no_success_or_half_write(
    secured_policy, monkeypatch, operation, stage  # noqa: F811
):
    f = secured_policy
    path, body = request_for(f, operation)
    app, before = formal_app(f, monkeypatch), facts(f)
    count, seen, execute = len(f.store.list_audits()), [], psycopg.Connection.execute
    prefix = (("INSERT INTO" if operation == "create" else "UPDATE") +
              " platform_business_policy.heads") if stage == "head" else (
                  "INSERT INTO platform_business_policy." +
                  ("outbox" if stage == "commit" else stage))

    def fail(c, query, *args, **kwargs):
        if isinstance(query, str) and query.startswith(prefix):
            seen.append(stage)
            # Missing outbox must fail at the unchanged deferred FK on owner commit.
            return execute(c, "SELECT 1" if stage == "commit" else "SELECT 1/0")
        return execute(c, query, *args, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "execute", fail)
        error(post(app, path, body), 503, "policy_store_unavailable")
    assert seen == [stage] and facts(f) == before
    audits = f.store.list_audits()
    assert len(audits) == count + 1 and audits[-1].decision is DecisionEffect.DENY
    error(response(app, ROOT + "/commands/" + body["idempotency_key"], token="writer"),
          404, "policy_not_found")
    assert facts(f) == before


@pytest.mark.parametrize("committed", [False, True])
def test_unknown_commit_only_reads_original_receipt_without_redispatch(
    secured_policy, monkeypatch, committed  # noqa: F811
):
    f = secured_policy
    path, body = request_for(f, "create")
    app, before = formal_app(f, monkeypatch), facts(f)
    attempted, commit = [], psycopg.Connection.commit

    def unknown(c):
        if attempted:
            return commit(c)
        attempted.append(True)
        if committed:
            commit(c)
        raise psycopg.OperationalError("private-failure-detail")

    with monkeypatch.context() as patch:
        patch.setattr(psycopg.Connection, "commit", unknown)
        error(post(app, path, body), 503, "policy_store_unavailable")
    after = facts(f)
    assert (after != before) is committed and attempted == [True]

    def no_write(*args, **kwargs):
        pytest.fail("unknown recovery redispatched a command")

    monkeypatch.setattr(app.state.business_policy_application, "command_in_context", no_write)
    for _ in range(2):
        readback = response(app, ROOT + "/commands/" + body["idempotency_key"], token="writer")
        if committed:
            assert readback[0] == 200 and readback[1]["actor_id"] == str(USER)
            head = response(app, ROOT + "/" + readback[1]["policy_id"], token="writer")[1]["head"]
            assert head["etag"] == 1 and head["enabled"] is False
        else:
            error(readback, 404, "policy_not_found")
    assert facts(f) == after  # Missing receipt is not permission to retry or change key.
    replace_grants(f, [])
    error(response(app, ROOT + "/commands/" + body["idempotency_key"], token="writer"),
          403, "policy_access_denied")
    assert facts(f) == after


def test_actor_binding_and_invalid_role_can_still_be_disabled(secured_policy, monkeypatch):  # noqa: F811
    f, app = secured_policy, formal_app(secured_policy, monkeypatch)
    body = create_request(f).model_dump(mode="json", exclude_none=True)
    own, other = post(app, ROOT, body), post(app, ROOT, body, "other")
    assert own[0] == other[0] == 201 and own[1]["policy_id"] != other[1]["policy_id"]
    assert own[1]["actor_id"] == str(USER) and other[1]["actor_id"] == str(f.other.id)
    for token, result in (("writer", own), ("other", other)):
        readback = response(app, ROOT + "/commands/" + body["idempotency_key"], token=token)
        assert readback[1] == result[1]
    target = ROOT + "/" + own[1]["policy_id"]
    state = {"expected_etag": 1, "idempotency_key": str(uuid4()), "confirmed": True}
    assert post(app, target + "/enable", state)[0] == 200
    PostgresBusinessRoleRepository(f.pg.dsn).set_role_status(ROLE, RoleStatus.DISABLED)
    state.update(expected_etag=2, idempotency_key=str(uuid4()))
    result = post(app, target + "/disable", state)
    assert result[0] == 200 and result[1]["enabled"] is False
    before = facts(f)
    state.update(expected_etag=3, idempotency_key=str(uuid4()))
    error(post(app, target + "/enable", state), 409, "policy_dependency_unavailable")
    assert facts(f) == before
