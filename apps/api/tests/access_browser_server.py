"""Disposable browser fixture: real platform stack, synthetic external OIDC only.

Never use this server for production. It binds loopback, resets only the named S1
test database, and serves only a dedicated ignored browser-harness build.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import os
import re
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import parse_qs, urlencode
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from test_access_postgres import validated_test_dsn

from agent_platform_api.authentication.keycloak import KeycloakIntrospectionVerifier
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.catalog import ADMIN_ACTIONS
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.main import create_app
from agent_platform_api.organization.service import OrganizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.organization_repository import PostgresOrganizationRepository
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService

PUBLIC_CLIENT = "access-browser-public"
AUDIENCE = "access-browser-api"
PRINCIPALS = ("admin", "reader", "unauthorized", "machine")
OIDC_PREFIX = "/synthetic-oidc/protocol/openid-connect"


@dataclass(frozen=True)
class AuthorizationCode:
    subject: str
    challenge: str
    expires_at: float


def reset_disposable_database(dsn: str) -> str:
    # The shared pure guard rejects URL overrides/ambient PG settings and pins
    # libpq hostaddr. Its exact returned DSN is also used for every seeded repository.
    dsn = validated_test_dsn(dsn)
    runners: tuple[
        MigrationRunner | OrganizationMigrationRunner | RoleMigrationRunner | AccessMigrationRunner,
        ...,
    ] = (
        MigrationRunner(dsn),
        OrganizationMigrationRunner(dsn),
        RoleMigrationRunner(dsn),
        AccessMigrationRunner(dsn),
    )
    for runner in reversed(runners):
        runner.down()
    for runner in runners:
        runner.up()
    return dsn


def fixture_application(dsn: str, origin: str, frontend: Path) -> FastAPI:
    issuer = origin + "/synthetic-oidc"
    identities = IdentityService(PostgresIdentityRepository(dsn))
    identities.register_identity_provider(name="Synthetic browser IdP", issuer=issuer)
    people = {name: identities.create_platform_user() for name in PRINCIPALS[:-1]}
    for name, person in people.items():
        identities.bind_identity(platform_user_id=person.id, issuer=issuer, subject=name)
    repository = PostgresAccessRepository(dsn)
    repository.bootstrap(people["admin"].id, trusted_issuer=issuer)
    platform_roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    business_roles = BusinessRoleService(PostgresBusinessRoleRepository(dsn))
    reader = platform_roles.create_role(code="browser_reader", name="Browser read-only catalog")
    creator = platform_roles.create_role(code="browser_creator", name="Browser revocable creator")
    for role, actions in (
        (reader, tuple(a for a in ADMIN_ACTIONS if a.action == "read")),
        (
            creator,
            tuple(
                a
                for a in ADMIN_ACTIONS
                if a.resource_type == "platform_role" and a.action == "create"
            ),
        ),
    ):
        repository.replace_role_policies(
            PermissionDomain.PLATFORM,
            role.id,
            tuple(
                PermissionPolicy(
                    id=uuid4(),
                    role_id=role.id,
                    domain=PermissionDomain.PLATFORM,
                    action=action.action,
                    resource_type=action.resource_type,
                    effect=DecisionEffect.ALLOW,
                )
                for action in actions
            ),
            expected_version=repository.policy_snapshot().version,
            actor_id=people["admin"].id,
        )
    for name in ("reader", "unauthorized"):
        platform_roles.assign_user(reader.id, people[name].id)
    assignment = platform_roles.assign_user(creator.id, people["reader"].id)
    machine = identities.create_service_identity(name="Synthetic browser machine")
    machines = PostgresMachineDirectory(dsn)
    machines.bind(machine.id, issuer, "machine", people["admin"].id)
    machine_role = business_roles.create_role(code="browser_machine", name="Browser machine role")
    machines.assign_role(machine.id, machine_role.id, people["admin"].id)
    confidential_client = "access-browser-introspection"
    # Only ephemeral synthetic credentials; none are printed, persisted, or returned to the browser.
    confidential_secret = secrets.token_urlsafe(32)
    verifier = KeycloakIntrospectionVerifier(
        issuer,
        AUDIENCE,
        confidential_client,
        confidential_secret,
        allow_loopback_http=True,
    )
    access = AccessApplication(
        repository,
        PostgresPrincipalDirectory(dsn),
        verifier,
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    application = create_app(
        identities,
        OrganizationService(PostgresOrganizationRepository(dsn)),
        platform_roles,
        business_roles,
        access_application=access,
    )
    codes: dict[str, AuthorizationCode] = {}
    tokens: dict[str, tuple[str, int]] = {}
    attempts: dict[str, tuple[dict[str, str], float]] = {}
    counts = {"authorization": 0, "pkce_exchange": 0, "introspection": 0}

    @application.get("/__access_harness/status")
    def status() -> dict[str, object]:
        return {
            "ready": True,
            "issuer": issuer,
            "subjects": {**{n: str(p.id) for n, p in people.items()}, "machine": str(machine.id)},
            "creator_role_id": str(creator.id),
            "creator_assignment_id": str(assignment.id),
            "protocol_counts": counts,
        }

    @application.get(OIDC_PREFIX + "/auth")
    def authorize(request: Request) -> HTMLResponse:
        fields = unique_fields(str(request.query_params))
        required = {
            "client_id": PUBLIC_CLIENT,
            "redirect_uri": origin + "/login",
            "response_type": "code",
            "scope": "openid",
            "response_mode": "query",
            "code_challenge_method": "S256",
        }
        if (
            any(fields.get(k) != v for k, v in required.items())
            or re.fullmatch(r"[A-Za-z0-9_-]{43}", fields.get("code_challenge", "")) is None
            or re.fullmatch(r"[A-Za-z0-9_-]{43}", fields.get("state", "")) is None
            or set(fields) != set(required) | {"code_challenge", "state"}
        ):
            raise HTTPException(400, "Invalid synthetic authorization request")
        attempt = secrets.token_urlsafe(32)
        attempts[attempt] = (fields, time.time() + 60)
        counts["authorization"] += 1
        buttons = "".join(
            f'<button name="subject" value="{name}">Continue as synthetic {name}</button>'
            for name in PRINCIPALS
        )
        return HTMLResponse(
            '<!doctype html><html lang="en"><meta charset="utf-8">'
            "<title>Synthetic enterprise SSO</title><h1>Synthetic enterprise SSO</h1>"
            "<p>Disposable acceptance fixture. No real credentials.</p>"
            f'<form method="post" action="{OIDC_PREFIX}/auth">'
            f'<input type="hidden" name="attempt" value="{html.escape(attempt)}">'
            f"{buttons}</form></html>",
            headers={"Cache-Control": "no-store"},
        )

    @application.post(OIDC_PREFIX + "/auth")
    async def select_subject(request: Request) -> RedirectResponse:
        fields = unique_fields((await request.body()).decode("ascii"))
        attempt = attempts.pop(fields.get("attempt", ""), None)
        if (
            set(fields) != {"subject", "attempt"}
            or fields["subject"] not in PRINCIPALS
            or attempt is None
            or attempt[1] < time.time()
        ):
            raise HTTPException(400, "Invalid synthetic login attempt")
        parameters = attempt[0]
        code = secrets.token_urlsafe(32)
        codes[code] = AuthorizationCode(
            fields["subject"],
            parameters["code_challenge"],
            time.time() + 60,
        )
        return RedirectResponse(
            origin
            + "/login?"
            + urlencode(
                {
                    "code": code,
                    "state": parameters["state"],
                    "iss": issuer,
                }
            ),
            status_code=303,
            headers={"Cache-Control": "no-store"},
        )

    @application.post(OIDC_PREFIX + "/token")
    async def token(request: Request) -> JSONResponse:
        fields = unique_fields((await request.body()).decode("ascii"))
        code = codes.pop(fields.get("code", ""), None)
        proof = fields.get("code_verifier", "")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(proof.encode()).digest())
        if (
            set(fields) != {"grant_type", "client_id", "code", "redirect_uri", "code_verifier"}
            or fields.get("grant_type") != "authorization_code"
            or fields.get("client_id") != PUBLIC_CLIENT
            or fields.get("redirect_uri") != origin + "/login"
            or re.fullmatch(r"[A-Za-z0-9._~-]{43,128}", proof) is None
            or code is None
            or code.expires_at < time.time()
            or not secrets.compare_digest(challenge.rstrip(b"=").decode(), code.challenge)
        ):
            raise HTTPException(400, "Invalid synthetic code exchange")
        access_token = secrets.token_urlsafe(32)
        tokens[access_token] = (code.subject, int(time.time()) + 600)
        counts["pkce_exchange"] += 1
        return JSONResponse(
            {"access_token": access_token, "token_type": "Bearer", "expires_in": 600},
            headers={"Cache-Control": "no-store"},
        )

    @application.post(OIDC_PREFIX + "/token/introspect")
    async def introspect(request: Request) -> JSONResponse:
        expected = (
            "Basic "
            + base64.b64encode(
                f"{confidential_client}:{confidential_secret}".encode(),
            ).decode()
        )
        if not secrets.compare_digest(request.headers.get("authorization", ""), expected):
            raise HTTPException(401, "Invalid synthetic client")
        fields = unique_fields((await request.body()).decode("ascii"))
        entry = tokens.get(fields.get("token", ""))
        counts["introspection"] += 1
        claims: dict[str, object] = {"active": False}
        if entry is not None and entry[1] > time.time():
            claims = {
                "active": True,
                "iss": issuer,
                "sub": entry[0],
                "aud": AUDIENCE,
                "client_id": PUBLIC_CLIENT,
                "token_type": "Bearer",
                "exp": entry[1],
            }
        return JSONResponse(claims, headers={"Cache-Control": "no-store"})

    @application.get("/{asset_path:path}")
    def frontend_asset(asset_path: str) -> FileResponse:
        candidate = (frontend / asset_path).resolve()
        if not candidate.is_relative_to(frontend):
            raise HTTPException(404)
        return FileResponse(candidate if candidate.is_file() else frontend / "index.html")

    return application


def unique_fields(encoded: str) -> dict[str, str]:
    try:
        fields = parse_qs(encoded, keep_blank_values=True, strict_parsing=True, max_num_fields=16)
    except ValueError:
        raise HTTPException(400, "Invalid synthetic request") from None
    if any(len(values) != 1 for values in fields.values()):
        raise HTTPException(400, "Ambiguous synthetic request")
    return {name: values[0] for name, values in fields.items()}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--initialize-disposable-db", action="store_true", required=True)
    parser.add_argument("--frontend-dir", type=Path, required=True)
    parser.add_argument("--port", type=int, default=18080)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[3]
    frontend = args.frontend_dir.resolve()
    if not frontend.is_relative_to(root / ".local" / "access-control-browser"):
        parser.error("Frontend must be a dedicated ignored access-control-browser build")
    if not (frontend / "index.html").is_file() or not 1024 <= args.port <= 65535:
        parser.error("Existing frontend build and non-privileged loopback port required")
    dsn = os.environ.get("S1_TEST_DATABASE_URL", "")
    dsn = reset_disposable_database(dsn)
    application = fixture_application(dsn, f"http://127.0.0.1:{args.port}", frontend)
    uvicorn.run(application, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
