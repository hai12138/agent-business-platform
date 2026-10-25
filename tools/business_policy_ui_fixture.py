"""Real formal API on a fresh owned PG; no supplied database target or inherited grants."""
from __future__ import annotations

import hmac
import json
import os
import socket
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
import uvicorn
from agent_platform_api import main as api
from agent_platform_api.authentication import (
    AuthenticatedExternalIdentity,
    AuthenticationError,
)
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.domain import Blueprint
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.identity_repository import (
    PostgresIdentityRepository,
)
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService
from business_fixtures import structurally_ready_blueprint
from business_policy_runtime_fixtures import call

from tools.analyst_owned_postgres import owned_postgres
from tools.local_acceptance.migrate import migration_plan

ISSUER = "https://policy-ui.example.test"


class OwnedUiApplication:
    """Per-run capability gates every loopback request; never wraps a target environment."""
    def __init__(self, app, nonce, business, actor):
        self.app, self.nonce = app, nonce
        self.business, self.actor = str(business), str(actor)

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = dict(scope.get("headers", []))
        allowed = hmac.compare_digest(headers.get(b"x-owned-policy-ui", b""), self.nonce.encode())
        if not allowed or scope["path"] == "/__owned_policy_ui__":
            body = json.dumps({"owner": self.nonce, "business": self.business, "actor": self.actor}
                              if allowed else {"error": "owned_fixture_required"}).encode()
            await send({"type": "http.response.start", "status": 200 if allowed else 403,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": body})
            return
        return await self.app(scope, receive, send)


class SyntheticVerifier:
    def verify(self, token):
        if token != "writer":
            raise AuthenticationError()
        return AuthenticatedExternalIdentity(ISSUER, token)


def browser_fixture(properties=None):
    """Prerequisites: existing role, Query and confirmed need; all policy operations use UI."""
    with owned_postgres() as pg:
        if properties is not None:
            properties.append({"id": pg.container_id, "volume": pg.volume, "port": pg.port})
        with psycopg.connect(pg.dsn) as connection:
            for _, statement in migration_plan():
                connection.execute(statement)
        identities = IdentityService(PostgresIdentityRepository(pg.dsn))
        admin, writer = identities.create_platform_user(), identities.create_platform_user()
        identities.register_identity_provider(name="（虚构）页面身份", issuer=ISSUER)
        identities.bind_identity(platform_user_id=admin.id, issuer=ISSUER, subject="admin")
        identities.bind_identity(platform_user_id=writer.id, issuer=ISSUER, subject="writer")
        store = PostgresAccessRepository(pg.dsn)
        store.bootstrap(admin.id, "TEST", trusted_issuer=ISSUER)
        roles = PlatformRoleService(PostgresPlatformRoleRepository(pg.dsn))
        manager = roles.create_role(code="ui-manager", name="（虚构）策略管理员")
        roles.assign_user(manager.id, writer.id)
        role = BusinessRoleService(PostgresBusinessRoleRepository(pg.dsn)).create_role(
            code="ui-role", name="（虚构）业务角色")
        access = AccessApplication(store, PostgresPrincipalDirectory(pg.dsn), SyntheticVerifier(),
                                   AuthorizationService(CasbinAuthorizationEngine()), "TEST")
        with pytest.MonkeyPatch.context() as environment:
            environment.setenv("PLATFORM_DATABASE_URL", pg.dsn)
            environment.setattr(api, "read_bootstrap_configuration_from_environment", lambda: None)
            app = api.create_app(access_application=access, business_policy_management_enabled=True,
                                 business_policy_runtime_enabled=True)
        model = app.state.modeling_service
        business = model.create(Blueprint.model_validate({
            **structurally_ready_blueprint("（虚构）页面闭环").model_dump(),
            "schema_version": "4", "runtime_definition": {},
        }), actor_id=writer.id, trace_id=uuid4()).id
        grants = tuple(PermissionPolicy(uuid4(), manager.id, PermissionDomain.PLATFORM,
            action, kind, DecisionEffect.ALLOW, DataScope.EXPLICIT_RESOURCES, "TEST", (target,))
            for kind, actions, target in (
                ("business_policy_management", ("read", "create", "update", "enable", "disable"),
                 business),
                ("business_definition", ("read", "update", "propose", "confirm", "bind", "freeze"),
                 business),
                ("business_role", ("read",), role.id),
            ) for action in actions)
        store.replace_role_policies(PermissionDomain.PLATFORM, manager.id, grants,
                                    expected_version=store.policy_snapshot().version,
                                    actor_id=admin.id)
        capability = {"id": str(uuid4()), "version": "1", "name": "（虚构）查询申请",
            "kind": "Query", "semantics": "read", "side_effects": "none", "intent": "sync",
            "authorization_requirement": {"resource_type": "business_capability", "action": "query",
                "any_of_roles": [{"resource_id": str(role.id), "version": role.updated_at.isoformat()}],
                "scope": "self_owned", "resource_ids": []}}
        f = SimpleNamespace(pg=pg, app=app, model=model, business=business, cap=capability,
                            actor=writer.id)
        proposal = call(f, "/proposals", {
            "expected_revision": model.get(business).revision,
            "interview": {"statement": "（虚构）已有能力和需求准备", "operations": [
                {"kind": "set_capabilities", "value": [capability]},
                {"kind": "detect_need", "value": {"kind": "business_permission_policy",
                    "description": "（虚构）查询约束需求", "mandatory": True}}]},
        }, 201)
        call(f, f"/proposals/{proposal['id']}/confirm", {"expected_revision": proposal["base_revision"]})
        f.need = model.get(business).blueprint.requirements[-1].id
        yield f


def main() -> None:
    root = Path(__file__).resolve().parents[1]
    properties = []
    fixture = browser_fixture(properties)
    try:
        f = next(fixture)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            listener.listen(64)
            port = listener.getsockname()[1]
            nonce = uuid4().hex
            owned_app = OwnedUiApplication(f.app, nonce, f.business, f.actor)
            server = uvicorn.Server(uvicorn.Config(owned_app, log_level="error", access_log=False))
            thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]}, daemon=True)
            thread.start()
            deadline = time.monotonic() + 15
            while not server.started:
                if not thread.is_alive() or time.monotonic() > deadline:
                    raise RuntimeError("owned_ui_api_start_failed")
                time.sleep(0.02)
            try:
                env = dict(os.environ, POLICY_UI_BASE=f"http://127.0.0.1:{port}",
                           POLICY_UI_OWNER=nonce,
                           POLICY_UI_BUSINESS=str(f.business), POLICY_UI_ACTOR=str(f.actor),
                           POLICY_UI_NEED=str(f.need), POLICY_UI_CAPABILITY=f.cap["id"])
                result = subprocess.run(["node", "tools/frontend-business-policy-live.mjs"],
                                        cwd=root, env=env, timeout=240, check=False)
                if result.returncode:
                    raise RuntimeError("owned_ui_browser_failed")
                current = f.model.get(f.business)
                assert current.blueprint.bindings[-1].requirement_id == f.need
                assert current.blueprint.capabilities[0].authorization.version == "3"
                assert current.revision > 2
            finally:
                server.should_exit = True
                thread.join(timeout=15)
                if thread.is_alive():
                    raise RuntimeError("owned_ui_api_stop_failed")
    finally:
        fixture.close()
        print(json.dumps({"owned_resources": properties, "cleanup": "fixture_finalized"}))


if __name__ == "__main__":
    main()
