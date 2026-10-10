"""Actual production graph and PostgreSQL; synthetic IdP, no real security data."""

from uuid import uuid4

import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_model_credential_ingress import assert_private, request

from agent_platform_api import main
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="owned PG required"),
]


def read(app, path, *, token="admin-token", query=b""):
    status, body, headers, _ = request(
        app, path=path, method="GET", token=token, chunks=(b"",), query=query
    )
    assert_private(headers)
    return status, body


@pytest.fixture
def application(secured: SecuredHttp, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("PLATFORM_DATABASE_URL", secured.store._dsn)
    monkeypatch.delenv("PLATFORM_CAPABILITY_RUNTIME", raising=False)
    monkeypatch.setattr(main, "build_access_application_from_environment", lambda: secured.access)
    return main.create_production_app()


def test_four_directory_reads_use_actual_production_composition_and_private_errors(
    secured, application, monkeypatch
):
    org = secured.organizations.create_organization(name="Synthetic root", code="root")
    root = secured.organizations.create_organization_unit(
        organization_id=org.id, parent_id=None, name="Root", code="root", sort_order=0
    )
    secured.organizations.create_organization_unit(
        organization_id=org.id,
        parent_id=root.id,
        name="Child",
        code="child",
        sort_order=0,
    )
    paths = (
        "/v1/identity-providers",
        f"/v1/platform-users/{secured.reader_id}/identity-bindings",
        "/v1/organizations",
        f"/v1/organizations/{org.id}/units",
    )
    assert application.state.security_directory.access is secured.access
    for path in paths:
        status, body = read(application, path)
        assert status == 200 and set(body) == {"items", "next_offset"}
        assert body["items"]
        assert read(application, path, token=None)[0] == 401
        assert read(application, path, token="reader-token")[0] == 403
        assert read(application, path, query=b"limit=1&limit=2")[0] == 422
    assert [row["id"] for row in read(application, paths[3])[1]["items"]] == [str(root.id)]
    assert read(application, f"/v1/platform-users/{uuid4()}/identity-bindings")[0] == 403
    # Existing middleware rejects malformed route selectors with a safe 403.
    assert read(application, "/v1/platform-users/invalid/identity-bindings")[0] == 403

    def fail(*args):
        raise ValueError("SYNTHETIC-INTERNAL-DETAIL-MUST-NOT-LEAK")

    monkeypatch.setattr(application.state.security_directory.repository, "read_page", fail)
    status, body = read(application, paths[0])
    assert status == 503 and "SYNTHETIC-INTERNAL" not in str(body)


def test_rejected_sources_do_not_change_visible_pagination(secured, application):
    visible = secured.organizations.create_organization(name="Visible", code="visible")
    role = secured.roles.create_role(
        code="exact-directory-reader", name="One readable organization"
    )
    secured.roles.assign_user(role.id, secured.reader_id)
    policy = PermissionPolicy(
        uuid4(),
        role.id,
        PermissionDomain.PLATFORM,
        "read",
        "organization",
        DecisionEffect.ALLOW,
        DataScope.EXPLICIT_RESOURCES,
        "default",
        resource_ids=(visible.id,),
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        (policy,),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )

    def pages():
        result = []
        offset = 0
        for _ in range(4):
            status, body = read(
                application,
                "/v1/organizations",
                token="reader-token",
                query=f"limit=1&offset={offset}".encode(),
            )
            assert status == 200
            result.append(body)
            if body["next_offset"] is None:
                return result
            offset = body["next_offset"]
        pytest.fail("one authorized row must not require a source-dependent page sequence")

    before = pages()
    for index in range(12):
        secured.organizations.create_organization(name="Denied", code=f"denied-{index}")
    assert pages() == before
    assert [row["id"] for page in before for row in page["items"]] == [str(visible.id)]
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        (),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    assert read(application, "/v1/organizations", token="reader-token")[0] == 403


def test_unconfigured_production_directory_remains_private(monkeypatch):
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    monkeypatch.setattr(main, "build_access_application_from_environment", lambda: None)
    app = main.create_production_app()
    for path in (
        "/v1/identity-providers",
        "/v1/organizations",
        f"/v1/platform-users/{uuid4()}/identity-bindings",
        f"/v1/organizations/{uuid4()}/units",
    ):
        assert read(app, path)[0] == 503
