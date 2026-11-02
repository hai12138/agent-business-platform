"""K03 qualification on fresh owned PG/Flowable; only the external IdP is synthetic.

No supplied DSN, live account, target container or existing service is accepted. The
production factory, HTTP DTOs, Casbin, repositories, transactions and runtime worker
are real. An unguessable per-run header confines the loopback fixture to its caller.
"""
from __future__ import annotations

import hmac
import json
import os
import socket
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from uuid import UUID, uuid4

import psycopg
import uvicorn
from agent_platform_api.authentication import (
    AuthenticatedExternalIdentity,
    AuthenticationError,
)
from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.domain import Blueprint, CapabilityDeclarationV4
from agent_platform_api.business.proposals import Interview, SetCapabilities
from agent_platform_api.business.service import ModelingService
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.business_repository import (
    PostgresBusinessRepository,
)
from agent_platform_api.persistence.business_resources import (
    PostgresModelingResourceCatalog,
)
from agent_platform_api.persistence.identity_repository import (
    PostgresIdentityRepository,
)
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService
from agent_platform_api.runtime.local_runtime import WorkflowRuntimeConfiguration
from fastapi import FastAPI
from runtime_fixtures import freeze_human_workflow
from starlette.types import Receive, Scope, Send

from tools.analyst_owned_postgres import (
    OwnedPg,
    OwnedResourceLimits,
    _docker,
    closed_environment,
    owned_postgres,
)
from tools.business_policy_owned_workflow import (
    OwnedWorkflow,
    _localhost_endpoint,
    owned_workflow,
)
from tools.local_acceptance.migrate import migration_plan

ISSUER = "https://k03-owned.example.test"
RESERVED_PORTS = {5173, 8000, 19443, 19444, 19445, 19446, 55432, 55433, 55434}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None



class SyntheticIdp:
    """Fixed synthetic identities; all platform mapping and decisions remain real."""

    def verify(self, token: str) -> AuthenticatedExternalIdentity:
        if token not in {"writer", "reader", "admin"}:
            raise AuthenticationError()
        return AuthenticatedExternalIdentity(ISSUER, token)


@contextmanager
def construction_environment(dsn: str) -> Iterator[None]:
    closed_environment()
    values = {
        "PLATFORM_DATABASE_URL": dsn, "PLATFORM_AUTHORIZATION_ENVIRONMENT": "TEST",
        "KEYCLOAK_ISSUER": ISSUER, "KEYCLOAK_AUDIENCE": "k03-synthetic",
        "KEYCLOAK_INTROSPECTION_CLIENT_ID": "k03-test",
        "KEYCLOAK_INTROSPECTION_CLIENT_SECRET": "synthetic-test-only",
    }
    previous = {key: os.environ.get(key) for key in values}
    try:
        os.environ.update(values)
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def docker_snapshot() -> dict[str, Any]:
    """Read-only identities/state, excluding credentials, container env and SQL."""
    endpoint = json.loads(_docker("", "context", "inspect", "--format",
                                  "{{json .Endpoints.docker.Host}}"))
    containers = {}
    for identifier in _docker(endpoint, "ps", "-aq", "--no-trunc").splitlines():
        item = json.loads(_docker(endpoint, "inspect", "--format",
            '{"id":{{json .Id}},"name":{{json .Name}},"image":{{json .Image}},'
            '"state":{{json .State.Status}},"ports":{{json .NetworkSettings.Ports}}}',
            identifier))
        containers[identifier] = item
    return {"containers": containers,
            "networks": sorted(_docker(endpoint, "network", "ls", "-q", "--no-trunc")
                               .splitlines()),
            "volumes": sorted(_docker(endpoint, "volume", "ls", "-q").splitlines())}


class OwnedUiApplication:
    def __init__(self, fixture: K03Fixture) -> None:
        self.fixture = fixture

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.fixture.app(scope, receive, send)
            return
        allowed = hmac.compare_digest(dict(scope["headers"]).get(b"x-owned-k03", b""),
                                      self.fixture.owner.encode())
        if not allowed or scope["path"] == "/__owned_k03__":
            body = json.dumps(self.fixture.public() if allowed else
                              {"error": "owned_fixture_required"}).encode()
            await send({"type": "http.response.start", "status": 200 if allowed else 403,
                        "headers": [(b"content-type", b"application/json")]})
            await send({"type": "http.response.body", "body": body})
            return
        await self.fixture.app(scope, receive, send)


@dataclass
class K03Fixture:
    pg: OwnedPg
    flowable: OwnedWorkflow
    app: FastAPI
    store: PostgresAccessRepository
    admin: UUID
    writer: UUID
    reader: UUID
    manager: UUID
    business: UUID
    version: UUID
    other_business: UUID
    other_version: UUID
    lost_business: UUID
    lost_version: UUID
    role: UUID
    capability: UUID
    action_capability: UUID
    rival_capability: UUID
    grants: tuple[PermissionPolicy, ...]
    owner: str
    base: str = ""

    def public(self) -> dict[str, str]:
        names = ("owner", "writer", "reader", "business", "version", "other_business",
                 "other_version", "lost_business", "lost_version", "role", "capability",
                 "action_capability", "rival_capability")
        return {name: str(getattr(self, name)) for name in names}

    def request(self, path: str, *, method: str = "GET", body: Any = None,
                actor: str = "writer") -> tuple[int, Any]:
        parsed = urlsplit(self.base)
        if (parsed.scheme != "http" or parsed.hostname != "localhost"
                or parsed.port is None or parsed.port <= 1024
                or parsed.port in RESERVED_PORTS or parsed.path or parsed.query
                or parsed.fragment or parsed.username or parsed.password
                or not path.startswith("/") or path.startswith("//")):
            raise ValueError("owned_k03_endpoint_required")
        self.pg.verify()
        self.flowable.verify()
        if self.base != _localhost_endpoint(parsed.port):
            raise ValueError("owned_k03_endpoint_required")
        request = Request(self.base + path, method=method,
            headers={"Authorization": "Bearer " + actor, "X-Owned-K03": self.owner,
                     "Content-Type": "application/json"},
            data=None if body is None else json.dumps(body).encode())
        opener = build_opener(ProxyHandler({}), NoRedirect())
        try:
            with opener.open(request, timeout=15) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            with error:
                return error.code, json.loads(error.read())

    def replace_grants(self, grants: tuple[PermissionPolicy, ...]) -> None:
        self.store.replace_role_policies(PermissionDomain.PLATFORM, self.manager,
            tuple(replace(policy, id=uuid4()) for policy in grants),
            expected_version=self.store.policy_snapshot().version, actor_id=self.admin)


def seed(pg: OwnedPg, flowable: OwnedWorkflow) -> K03Fixture:
    dsn = pg.dsn
    with psycopg.connect(dsn) as connection:
        for _, statement in migration_plan():
            connection.execute(statement)
        connection.execute("SET CONSTRAINTS ALL IMMEDIATE")
    identities = IdentityService(PostgresIdentityRepository(dsn))
    admin, writer, reader = (identities.create_platform_user() for _ in range(3))
    identities.register_identity_provider(name="K03 synthetic identity", issuer=ISSUER)
    for label, user in (("admin", admin), ("writer", writer), ("reader", reader)):
        identities.bind_identity(platform_user_id=user.id, issuer=ISSUER, subject=label)
    store = PostgresAccessRepository(dsn)
    store.bootstrap(admin.id, "TEST", trusted_issuer=ISSUER)
    roles = PlatformRoleService(PostgresPlatformRoleRepository(dsn))
    manager = roles.create_role(code="k03-writer", name="K03 exact TEST manager")
    readonly = roles.create_role(code="k03-reader", name="K03 read only")
    roles.assign_user(manager.id, writer.id)
    roles.assign_user(readonly.id, reader.id)
    capability, action_capability, rival_capability = uuid4(), uuid4(), uuid4()

    version, role = freeze_human_workflow(dsn, writer.id, reader.id)
    selected = BusinessRoleService(PostgresBusinessRoleRepository(dsn)).get_role(role)
    model = ModelingService(PostgresBusinessRepository(dsn),
                            catalog=PostgresModelingResourceCatalog(dsn))
    draft = model.get(version.business_id)
    draft = model.save(draft.id, draft.revision, Blueprint.model_validate({
        **draft.blueprint.model_dump(mode="json"), "schema_version": "4",
    }), actor_id=writer.id, trace_id=uuid4())
    capabilities = tuple(CapabilityDeclarationV4.model_validate({
            "id": str(identifier), "version": "1", "name": "K03 " + label,
            "kind": kind, "semantics": "Owned qualification " + label,
            "side_effects": "none" if kind == "Query" else "workflow",
            "intent": "sync" if kind == "Query" else "async",
            "authorization_requirement": {
                "resource_type": "business_capability", "action": kind.lower(),
                "any_of_roles": [{"resource_id": str(role),
                                  "version": selected.updated_at.isoformat()}],
                "scope": "all", "resource_ids": [],
                **({"workflow_operation": "start"} if kind == "Action" else {}),
            },
        }) for identifier, kind, label in ((capability, "Query", "Query"),
            (action_capability, "Action", "Start"), (rival_capability, "Query", "Other Query")))
    proposal = model.propose(draft.id, draft.revision, Interview(
        statement="Explicit synthetic K03 capability declarations",
        operations=(SetCapabilities(value=capabilities),)), actor_id=writer.id, trace_id=uuid4())
    draft = model.confirm(draft.id, proposal.id, draft.revision,
                          actor_id=writer.id, trace_id=uuid4())
    version = model.freeze(draft.id, draft.revision, actor_id=writer.id, trace_id=uuid4())
    other, _ = freeze_human_workflow(dsn, writer.id, reader.id)
    lost, _ = freeze_human_workflow(dsn, writer.id, reader.id)
    grants = tuple(PermissionPolicy(uuid4(), manager.id, PermissionDomain.PLATFORM,
        action, kind, DecisionEffect.ALLOW, DataScope.EXPLICIT_RESOURCES, "TEST", targets)
        for kind, actions, targets in (
            ("business_definition", ("read", "freeze"),
             (version.business_id, other.business_id, lost.business_id)),
            ("workflow_deployment", ("deploy",), (version.business_id, lost.business_id)),
            ("permission_policy", ("read", "update"), (role,)),
            ("business_role", ("read",), (role,)),
            ("business_role_assignment", ("read",), (role,)),
        ) for action in actions)
    store.replace_role_policies(PermissionDomain.PLATFORM, manager.id, grants,
        expected_version=store.policy_snapshot().version, actor_id=admin.id)
    read_grants = tuple(replace(p, id=uuid4(), role_id=readonly.id) for p in grants
                        if p.action == "read" or
                        (p.resource_type == "business_definition" and p.action == "freeze"))
    store.replace_role_policies(PermissionDomain.PLATFORM, readonly.id, read_grants,
        expected_version=store.policy_snapshot().version, actor_id=admin.id)
    from agent_platform_api.main import create_production_app

    engine = flowable.adapter()
    config = WorkflowRuntimeConfiguration(dsn, engine, engine, engine, engine, engine,
                                          poll_seconds=0.1)
    with construction_environment(dsn):
        app = create_production_app(workflow_runtime=config)
    access = app.state.access_application
    assert access.authorization.platform_access_mode is PlatformAccessMode.ENFORCED
    # External IdP is the sole replacement Port; no factories/DTOs/SQL/results are patched.
    access.verifier = SyntheticIdp()
    return K03Fixture(pg, flowable, app, store, admin.id, writer.id, reader.id, manager.id,
                      version.business_id, version.id, other.business_id, other.id,
                      lost.business_id, lost.id,
                      role, capability, action_capability, rival_capability, grants, uuid4().hex)


@contextmanager
def owned_k03(
    properties: dict[str, Any], *, pg_limits: OwnedResourceLimits | None = None,
    workflow_limits: OwnedResourceLimits | None = None,
) -> Iterator[K03Fixture]:
    before = docker_snapshot()
    properties["docker_before"] = before
    folder = os.environ.get("K03_EVIDENCE_DIR")
    if folder:
        path = Path(folder)
        assert path.is_absolute()
        path.mkdir(parents=True, exist_ok=True)
        with (path / ("docker-before-" + uuid4().hex + ".json")).open("x") as stream:
            json.dump(before, stream, indent=2)
    try:
        workflow_scope = (owned_workflow() if pg_limits is None and workflow_limits is None else
                          owned_workflow(resource_limits=workflow_limits,
                                         database_resource_limits=pg_limits))
        postgres_scope = (owned_postgres() if pg_limits is None else
                          owned_postgres(resource_limits=pg_limits))
        with workflow_scope as flowable, postgres_scope as pg:
            properties["flowable"] = asdict(flowable)
            properties["platform_pg"] = asdict(pg)
            assert pg.container_id != flowable.database.container_id
            assert pg.volume != flowable.database.volume and pg.port != flowable.database.port
            fixture = seed(pg, flowable)
            with socket.socket() as listener:
                listener.bind(("127.0.0.1", 0))
                listener.listen(64)
                port = listener.getsockname()[1]
                if port in RESERVED_PORTS:
                    raise ValueError("owned_k03_reserved_port")
                fixture.base = _localhost_endpoint(port)
                server = uvicorn.Server(uvicorn.Config(OwnedUiApplication(fixture),
                    log_level="error", access_log=False, timeout_graceful_shutdown=10))
                thread = threading.Thread(target=server.run, kwargs={"sockets": [listener]},
                                          daemon=True)
                thread.start()
                try:
                    deadline = time.monotonic() + 20
                    while not server.started:
                        if not thread.is_alive() or time.monotonic() > deadline:
                            raise RuntimeError("owned_k03_api_start_failed")
                        time.sleep(0.02)
                    assert fixture.app.state.workflow_runtime.active
                    properties["api_port"] = port
                    properties["production_factory"] = "create_production_app"
                    properties["synthetic_boundary"] = "external IdP only"
                    yield fixture
                finally:
                    server.should_exit = True
                    thread.join(timeout=20)
                    assert not thread.is_alive(), "owned API/worker did not stop"
                    assert not fixture.app.state.workflow_runtime.active
                    properties["api_worker_stopped"] = True
            with socket.socket() as probe:
                probe.settimeout(0.2)
                assert probe.connect_ex(("127.0.0.1", port)) != 0
            properties["api_port_closed"] = True
            pg.verify()
            flowable.verify()
    finally:
        after = docker_snapshot()
        properties["docker_after"] = after
        properties["docker_restored"] = after == before
        assert after == before, "pre-existing Docker objects changed or owned cleanup incomplete"
