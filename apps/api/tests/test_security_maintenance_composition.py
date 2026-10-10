"""Actual production factory and PostgreSQL; independently authorized fictional metadata."""

import json
from collections.abc import Iterator
from typing import Any
from uuid import uuid4

import psycopg
import pytest
from fastapi import FastAPI
from psycopg import sql
from psycopg.conninfo import make_conninfo
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN, validated_test_dsn
from test_model_credential_ingress import assert_private, request

from agent_platform_api import main
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.fact_migrations import FactOutboxMigrationRunner
from agent_platform_api.persistence.migrations import (
    MIGRATION_ROOT,
    MigrationRunner,
    OrganizationMigrationRunner,
)
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@pytest.fixture
def database() -> Iterator[str]:
    # A new random database on the already owned test server. Never the manual instance or 55438.
    assert DSN is not None
    base = validated_test_dsn(DSN)
    name = "maintenance_composition_" + uuid4().hex
    with psycopg.connect(base, autocommit=True) as connection:
        assert connection.execute("SELECT current_database(), current_user").fetchone() == (
            "s1_identity_test",
            "s1_identity_test",
        )
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    dsn = make_conninfo(base, dbname=name)
    try:
        for runner in (
            MigrationRunner,
            OrganizationMigrationRunner,
            RoleMigrationRunner,
            AccessMigrationRunner,
            FactOutboxMigrationRunner,
        ):
            runner(dsn).up()
        with psycopg.connect(dsn) as connection:
            connection.execute(
                (MIGRATION_ROOT / "0065_human_profile_metadata_revision.up.sql").read_text()
            )
        yield dsn
    finally:
        # Retained-history down is deliberately not bypassed; only this disposable DB is removed.
        with psycopg.connect(base, autocommit=True) as connection:
            connection.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))


@pytest.fixture
def application(secured: SecuredHttp, monkeypatch: pytest.MonkeyPatch) -> FastAPI:
    monkeypatch.setenv("PLATFORM_DATABASE_URL", secured.store._dsn)
    monkeypatch.delenv("PLATFORM_CAPABILITY_RUNTIME", raising=False)
    monkeypatch.setattr(main, "build_access_application_from_environment", lambda: secured.access)
    app = main.create_production_app()
    assert app.state.security_maintenance.access is secured.access
    assert app.state.security_maintenance.repository._dsn == secured.store._dsn
    return app


def call(
    app: FastAPI,
    path: str,
    *,
    method: str = "GET",
    body: dict[str, Any] | None = None,
    token: str | None = "admin-token",
    query: bytes = b"",
) -> tuple[int, dict[str, object]]:
    status, result, headers, _ = request(
        app,
        path=path,
        method=method,
        token=token,
        chunks=(json.dumps(body).encode() if body is not None else b"",),
        query=query,
    )
    assert_private(headers)
    return status, result


def profile_grant(secured: SecuredHttp) -> None:
    role = secured.roles.create_role(code="exact-profile-editor", name="Explicit profile authority")
    secured.roles.assign_user(role.id, secured.admin_id)
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                role.id,
                PermissionDomain.PLATFORM,
                action,
                "platform_user_profile",
                DecisionEffect.ALLOW,
                environment="default",
            )
            for action in ("read", "update")
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )


def test_profile_does_not_inherit_admin_grant_and_persists_exact_revision(
    secured: SecuredHttp, application: FastAPI
) -> None:
    path = f"/v1/platform-users/{secured.reader_id}/profile"
    assert call(application, path)[0] == 403  # Old bootstrap cannot read contacts.
    profile_grant(secured)
    status, empty = call(application, path)
    assert status == 200 and empty["revision"] == 0 and empty["profile"] is None
    fields = {
        "name": "Fictional Person",
        "username": "synthetic-local",
        "phone": "+8612345678901",
        "email": "fiction@example.test",
    }
    body = {"expected_revision": 0, "profile": fields}
    status, stored = call(application, path, method="PUT", body=body)
    assert status == 200 and stored["revision"] == 1 and stored["profile"] == fields
    assert call(application, path)[1] == stored
    assert call(application, path, method="PUT", body=body)[0] == 409
    assert call(application, path, token="reader-token")[0] == 403
    # Safe receipts/outbox retain identities and revisions, never contact values.
    with psycopg.connect(secured.store._dsn) as connection:
        outbox = connection.execute(
            "SELECT facts FROM platform_fact.outbox WHERE aggregate_type='human_profile'"
        ).fetchall()
        history = connection.execute(
            "SELECT changed_fields FROM platform_security_maintenance.revision_history "
            "WHERE aggregate_type='human_profile'"
        ).fetchall()
    assert len(outbox) == len(history) == 1
    assert fields["phone"] not in json.dumps(outbox) and fields["email"] not in json.dumps(outbox)
    assert set(history[0][0]) == set(fields)


def test_org_unit_metadata_cas_detects_existing_lifecycle_writes(
    secured: SecuredHttp, application: FastAPI
) -> None:
    org = secured.organizations.create_organization(name="Fictional organization", code="fiction")
    unit = secured.organizations.create_organization_unit(
        organization_id=org.id, parent_id=None, name="Fictional root", code="root", sort_order=0
    )
    for collection, identity, extras in (
        ("organizations", org.id, {}),
        ("organization-units", unit.id, {"sort_order": 2}),
    ):
        path = f"/v1/{collection}/{identity}/metadata"
        status, before = call(application, path)
        assert status == 200 and before["revision"] == 1
        body = {"expected_revision": 1, "name": "Renamed", "code": "renamed", **extras}
        assert call(application, path, method="PUT", body=body)[1]["revision"] == 2
        assert call(application, path, method="PUT", body=body)[0] == 409
    # A legacy no-op advances revision while metadata editing remains authorized.
    from test_access_http import access_request, bearer

    status, _ = access_request(
        application,
        "PATCH",
        f"/v1/organizations/{org.id}",
        {"status": "enabled"},
        bearer("admin-token"),
    )
    assert status == 200
    path = f"/v1/organizations/{org.id}/metadata"
    assert call(application, path)[1]["revision"] == 3
    assert (
        call(
            application,
            path,
            method="PUT",
            body={"expected_revision": 2, "name": "Stale", "code": "stale"},
        )[0]
        == 409
    )
    # Disabling the organization rejects even a fresh revision before CAS is considered.
    status, _ = access_request(
        application,
        "PATCH",
        f"/v1/organizations/{org.id}",
        {"status": "disabled"},
        bearer("admin-token"),
    )
    assert status == 200
    assert call(application, path)[1]["revision"] == 4
    assert (
        call(
            application,
            path,
            method="PUT",
            body={"expected_revision": 4, "name": "Blocked", "code": "blocked"},
        )[0]
        == 403
    )


def test_all_metadata_routes_and_errors_are_private_with_safe_validation(
    secured: SecuredHttp, application: FastAPI, monkeypatch: pytest.MonkeyPatch
) -> None:
    org = secured.organizations.create_organization(name="Fiction", code="fiction")
    unit = secured.organizations.create_organization_unit(
        organization_id=org.id, parent_id=None, name="Root", code="root", sort_order=0
    )
    profile_grant(secured)
    paths = (
        f"/v1/platform-users/{secured.reader_id}/profile",
        f"/v1/organizations/{org.id}/metadata",
        f"/v1/organization-units/{unit.id}/metadata",
    )
    for path in paths:
        assert call(application, path)[0] == 200
        assert call(application, path, token=None)[0] == 401
        assert call(application, path, token="reader-token")[0] == 403
        assert call(application, path, query=b"unexpected=1")[0] == 422
        assert call(application, path, method="PUT", body={"raw-contact": "DO-NOT-ECHO"}) == (
            422,
            {"code": "metadata_validation"},
        )
        assert call(application, path, method="DELETE")[0] == 403
    assert call(application, "/v1/platform-users/not-a-uuid/profile")[0] == 403
    assert call(
        application,
        paths[0],
        method="PUT",
        body={
            "expected_revision": 0,
            "profile": {
                "name": "DO-NOT-ECHO" * 1800,
                "username": "synthetic",
                "phone": "1234567890",
                "email": None,
            },
        },
    ) == (422, {"code": "metadata_validation"})  # Above credential-only 16KB, ordinary limit stays.

    def unavailable(_: object) -> None:
        raise ValueError("SYNTHETIC-INTERNAL-DETAIL")

    monkeypatch.setattr(
        application.state.security_maintenance.repository, "get_organization", unavailable
    )
    status, body = call(application, paths[1])
    assert status == 503 and "SYNTHETIC-INTERNAL" not in str(body)


def test_unconfigured_metadata_has_private_503(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    monkeypatch.setattr(main, "build_access_application_from_environment", lambda: None)
    app = main.create_production_app()
    for collection, suffix in (
        ("platform-users", "profile"),
        ("organizations", "metadata"),
        ("organization-units", "metadata"),
    ):
        assert call(app, f"/v1/{collection}/{uuid4()}/{suffix}")[0] == 503
