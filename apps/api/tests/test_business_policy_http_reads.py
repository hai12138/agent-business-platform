from contextlib import contextmanager
from dataclasses import replace
from uuid import uuid4

import psycopg
import pytest
from business_policy_fixtures import replace_grants, secured_policy  # noqa: F401
from test_business_policy_application import create_request
from test_business_policy_authorized_replay import facts, prepare
from test_business_policy_http import ROOT, composed
from test_business_policy_http_security import error
from test_business_policy_impact_reads import impact_fixture, publication_grant
from test_business_policy_schema import BUSINESS, POLICY, ROLE
from test_security_directory_http import response

from agent_platform_api.business.policy_commands import RevisePolicy, SetPolicyState
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.domain import RoleStatus
from agent_platform_api.role.service import BusinessRoleService

pytestmark = pytest.mark.integration


def test_http_lists_history_filter_and_disabled_reference_retention(secured_policy):  # noqa: F811
    f, body = secured_policy, create_request(secured_policy)
    created = f.service.command("writer", BUSINESS, "create", body).receipt
    roles = BusinessRoleService(PostgresBusinessRoleRepository(f.pg.dsn))
    role = roles.create_role(code="http-hidden-role", name="（虚构）隐藏角色")
    grant = replace(next(p for p in f.grants if p.resource_type == "business_role"),
                    id=uuid4(), resource_ids=(role.id,))
    replace_grants(f, (*f.grants, grant))
    for etag in (1, 2):
        value = body.definition.model_dump(exclude_none=True)
        if etag == 1:
            value["any_of_roles"] = [{"resource_id": role.id,
                                     "version": role.updated_at.isoformat()}]
        f.service.command("writer", BUSINESS, "revise", RevisePolicy(expected_etag=etag,
            idempotency_key=uuid4(), definition=value), POLICY)
    replace_grants(f, f.grants)
    roles.set_role_status(ROLE, RoleStatus.DISABLED)
    app, before = composed(f), facts(f)
    a = response(app, ROOT + "?limit=1", token="writer")[1]
    b = response(app, ROOT + "?limit=1&offset=1", token="writer")[1]
    assert [a["items"][0]["head"]["id"], b["items"][0]["head"]["id"]] == [
        str(i) for i in sorted((POLICY, created.policy_id))]
    assert a["next_offset"] == 1 and b["next_offset"] is None
    assert response(app, ROOT + f"?query=%20{POLICY}%20", token="writer")[1]["items"] == [
        next(x["items"][0] for x in (a, b) if x["items"][0]["head"]["id"] == str(POLICY))]
    for offset, version in ((0, 3), (1, 1)):
        status, page, _ = response(app, f"{ROOT}/{POLICY}/versions?limit=1&offset={offset}",
                                   token="writer")
        assert status == 200 and [v["version"] for v in page["items"]] == [version]
        assert page["next_offset"] == (1 if offset == 0 else None)
        assert str(role.id) not in str(page) and "workflow_operation" not in str(page)
    error(response(app, f"{ROOT}/{POLICY}/versions/2", token="writer"), 403, "policy_access_denied")
    assert response(app, ROOT + "?offset=" + "9" * 30, token="writer")[1]["items"] == []
    assert facts(f) == before


def test_http_impact_visible_page_and_current_revoke(secured_policy):  # noqa: F811
    f = secured_policy
    sources, _ = impact_fixture(f)
    publication_grant(f, (sources[1].id, sources[3].id))
    app, before = composed(f), facts(f)
    seen = []
    for offset in range(4):
        status, page, _ = response(app, f"{ROOT}/{POLICY}/impact?limit=1&offset={offset}",
                                   token="writer")
        assert status == 200 and page["next_offset"] == (offset + 1 if offset < 3 else None)
        seen.extend(page["items"])
    assert [(i["business_version_id"], i["policy_version"]) for i in seen] == [
        (str(s.id), v) for s in (sources[1], sources[3]) for v in (1, 2)]
    replace_grants(f, f.grants)
    page = response(app, f"{ROOT}/{POLICY}/impact", token="writer")[1]
    assert page["items"] == [] and page["next_offset"] is None and facts(f) == before


@pytest.mark.parametrize("op", ["create", "revise", "enable", "disable"])
def test_http_original_receipt_current_action_and_unknown_read_only(secured_policy, op):  # noqa: F811
    f = secured_policy
    body, target = prepare(f, op)
    result = f.service.command("writer", BUSINESS, op, body, target).receipt
    f.service.command("writer", BUSINESS, "disable" if result.enabled else "enable",
        SetPolicyState(expected_etag=result.head_etag, idempotency_key=uuid4(), confirmed=True),
        result.policy_id)
    app, before = composed(f), facts(f)
    path = f"{ROOT}/commands/{body.idempotency_key}"
    assert response(app, path, token="writer")[1] == result.model_dump(mode="json")
    error(response(app, path, token="other"), 404, "policy_not_found")
    error(response(app, f"{ROOT}/commands/{uuid4()}", token="writer"), 404, "policy_not_found")
    action = "update" if op == "revise" else op
    replace_grants(f, [p for p in f.grants if not (
        p.resource_type == "business_policy_management" and p.action == action)])
    error(response(app, path, token="writer"), 403, "policy_access_denied")
    assert facts(f) == before


@pytest.mark.parametrize("fault", ["store", "commit"])
def test_http_never_releases_read_success_on_required_failure(secured_policy, monkeypatch, fault):  # noqa: F811
    f, app = secured_policy, composed(secured_policy)
    before, execute, transaction = facts(f), psycopg.Connection.execute, f.store.transaction
    def fail(c, query, *args, **kwargs):
        if isinstance(query, str) and query.startswith("SELECT h.id,h.business_id"):
            return execute(c, "SELECT 1/0")
        return execute(c, query, *args, **kwargs)
    @contextmanager
    def failed_commit():
        with transaction():
            yield
            raise RuntimeError("private-failure-detail")
    with monkeypatch.context() as patch:
        if fault == "store":
            patch.setattr(psycopg.Connection, "execute", fail)
        else:
            patch.setattr(f.store, "transaction", failed_commit)
        error(response(app, f"{ROOT}/{POLICY}", token="writer"), 503, "policy_store_unavailable")
    assert facts(f) == before and f.store.list_audits()[-1].decision.value == "deny"
    assert response(app, f"{ROOT}/{POLICY}", token="writer")[0] == 200
