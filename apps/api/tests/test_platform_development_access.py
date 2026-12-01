"""Temporary permission mode: real evaluator/HTTP boundary, memory stores, no sockets or DB."""

from __future__ import annotations

import asyncio
import importlib
import json
import subprocess
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID, uuid4

import pytest
import uvicorn
from fastapi import FastAPI
from starlette.types import ASGIApp, Message

from agent_platform_api.authentication import AuthenticatedExternalIdentity, AuthenticationError
from agent_platform_api.authorization.api import router
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.catalog import ACTION_CATALOG
from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    AuthorizationDecision,
    DecisionEffect,
    HumanTaskFacts,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
    TaskActorRelation,
)
from agent_platform_api.authorization.http import AccessMiddleware
from agent_platform_api.authorization.menus import MENU_ACTIONS
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory


def service(mode: PlatformAccessMode = PlatformAccessMode.DEVELOPMENT) -> AuthorizationService:
    return AuthorizationService(CasbinAuthorizationEngine(), platform_access_mode=mode)


def context(environment: str = "TEST") -> AuthorizationContext:
    return AuthorizationContext(
        PrincipalFacts(Subject(uuid4(), SubjectKind.HUMAN), True),
        "read",
        ResourceFacts("platform_role", PermissionDomain.PLATFORM, environment=environment),
    )


@pytest.mark.parametrize("environment", ["TEST", "default", "platform", "system"])
def test_all_known_platform_actions_allow_without_grants_and_despite_rbac_deny(
    environment: str,
) -> None:
    """Use the actual catalog, not a model-only or manually copied action list."""
    initial = context(environment)
    role = uuid4()
    principal = replace(initial.principal, platform_roles=(role,))
    observed = set()
    for item in ACTION_CATALOG:
        if item.domain is not PermissionDomain.PLATFORM:
            continue
        target = replace(
            initial,
            principal=principal,
            action=item.action,
            resource=ResourceFacts(item.resource_type, item.domain, environment=environment),
        )
        denied = PermissionPolicy(
            uuid4(),
            role,
            item.domain,
            item.action,
            item.resource_type,
            DecisionEffect.DENY,
            environment=environment,
        )
        for policies in ((), (denied,)):
            decision = service().authorize(target, policies, policy_version=17, trace_id="fixture")
            if item.resource_type == "business_policy_management":
                assert not decision.allowed
            else:
                assert decision.allowed
                assert decision.decision_code == "development_platform_access"
            assert decision.policy_version == 17 and decision.trace_id == "fixture"
            assert decision.subject_id == principal.subject.id and decision.timestamp.tzinfo
        observed.add((item.resource_type, item.action))
    assert set(MENU_ACTIONS) <= observed


def test_default_and_reenabled_strict_mode_retain_real_rbac() -> None:
    target = context()
    assert service().authorize(target, (), policy_version=1).allowed
    assert (
        not AuthorizationService(CasbinAuthorizationEngine())
        .authorize(target, (), policy_version=1)
        .allowed
    )
    role = uuid4()
    target = replace(target, principal=replace(target.principal, platform_roles=(role,)))
    denied = PermissionPolicy(
        uuid4(),
        role,
        PermissionDomain.PLATFORM,
        "read",
        "platform_role",
        DecisionEffect.DENY,
        environment="TEST",
    )
    result = service(PlatformAccessMode.ENFORCED).authorize(target, (denied,), policy_version=1)
    assert not result.allowed and result.decision_code == "explicit_deny"
    with pytest.raises(ValueError, match="invalid_platform_access_mode"):
        AuthorizationService(CasbinAuthorizationEngine(), platform_access_mode="development")  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "case,code",
    [
        ("disabled", "principal_disabled"),
        ("principal_facts", "facts_unavailable"),
        ("resource_facts", "facts_unavailable"),
        ("unknown", "unknown_action"),
        ("owner", "credential_owner_mismatch"),
        ("organization", "organization_context_mismatch"),
        ("prod", "development_prod_forbidden"),
    ],
)
def test_development_retains_invariants(case: str, code: str) -> None:
    target = context()
    if case == "disabled":
        target = replace(target, principal=replace(target.principal, enabled=False))
    elif case == "principal_facts":
        target = replace(target, principal=replace(target.principal, facts_complete=False))
    elif case == "resource_facts":
        target = replace(target, resource=replace(target.resource, facts_complete=False))
    elif case == "unknown":
        target = replace(target, action="invented_action")
    elif case == "owner":
        target = replace(
            target,
            resource=replace(
                target.resource,
                resource_type="model_credential",
                owner=Subject(uuid4(), SubjectKind.HUMAN),
            ),
        )
    elif case == "organization":
        target = replace(target, organization_id=uuid4())
    else:
        target = replace(target, resource=replace(target.resource, environment="PROD"))
    decision = service().authorize(target, (), policy_version=1)
    assert not decision.allowed and decision.decision_code == code


def test_service_principal_and_business_runtime_are_not_granted() -> None:
    target = context()
    machine = replace(
        target,
        principal=replace(
            target.principal,
            subject=Subject(uuid4(), SubjectKind.SERVICE),
        ),
    )
    assert not service().authorize(machine, (), policy_version=1).allowed
    for item in ACTION_CATALOG:
        if item.domain is not PermissionDomain.BUSINESS:
            continue
        business = replace(
            target,
            action=item.action,
            resource=ResourceFacts(
                item.resource_type,
                item.domain,
                environment="TEST",
                business_id=uuid4(),
                business_version_id=uuid4(),
            ),
        )
        assert not service().authorize(business, (), policy_version=1).allowed
    task = replace(
        target,
        action="approve",
        resource=ResourceFacts(
            "human_task",
            PermissionDomain.BUSINESS,
            environment="TEST",
            business_id=uuid4(),
            business_version_id=uuid4(),
            human_task=HumanTaskFacts(
                (TaskActorRelation.ASSIGNEE,),
                assignee=target.principal.subject,
                applicant=target.principal.subject,
                forbid_self_approval=True,
            ),
        ),
    )
    assert service().authorize(task, (), policy_version=1).decision_code == "self_approval_denied"


def test_credential_service_owner_and_absent_material_guards_survive_mode() -> None:
    from agent_platform_api.authorization.errors import AccessDeniedError
    from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority

    _, access, repository = application()
    authority = PlatformCredentialAuthority(access)
    subject = cast(MemoryDirectory, access.directory).subject
    registry, trace = uuid4(), uuid4()
    authority.require(subject, "model_credential", "use", registry, subject.id, trace)
    assert repository.audits[-1].decision_code == "development_platform_access"
    with pytest.raises(AccessDeniedError):
        authority.require(subject, "model_credential", "use", registry, uuid4(), trace)
    with pytest.raises(AccessDeniedError):
        authority.require(subject, "model_credential", "use", registry, None, trace)


def test_analyst_owner_guard_still_denies_before_platform_permission() -> None:
    from agent_platform_api.analyst.application import AnalystApplication
    from agent_platform_api.authorization.errors import AccessDeniedError

    actor = Subject(uuid4(), SubjectKind.HUMAN)
    repository = SimpleNamespace(
        transaction=MemoryRepository("TEST").transaction,
        get=lambda _: SimpleNamespace(owner_id=uuid4()),
    )
    called: list[tuple[Any, ...]] = []
    modeling = SimpleNamespace(
        access=SimpleNamespace(current_subject=lambda: actor, authorization=service()),
        service=SimpleNamespace(),
        perform=lambda *args: called.append(args),
    )
    analyst = AnalystApplication(cast(Any, modeling), cast(Any, repository))
    with pytest.raises(AccessDeniedError):
        analyst.get(uuid4())
    assert called == []


class MemoryRepository:
    def __init__(self, environment: str) -> None:
        self.environment = environment
        self.audits: list[AuthorizationDecision] = []

    @contextmanager
    def transaction(self) -> Iterator[None]:
        yield

    def trust_configuration(self) -> tuple[str, str]:
        return self.environment, "https://offline.example.test"

    def policy_state(self) -> tuple[int, bool]:
        return 1, True

    def policy_snapshot(self) -> PolicySnapshot:
        return PolicySnapshot(1, (), True)

    def append_audit(self, decision: AuthorizationDecision) -> None:
        self.audits.append(decision)

    def append_audits(self, decisions: Sequence[AuthorizationDecision]) -> None:
        self.audits.extend(decisions)


class MemoryDirectory:
    def __init__(self) -> None:
        self.subject = Subject(uuid4(), SubjectKind.HUMAN)

    def resolve(self, issuer: str, identity: str) -> Subject | None:
        return self.subject if identity == "known-human" else None

    def agent_tenant(self, agent_id):  # type: ignore[no-untyped-def]
        return None

    def tenant_names(self, ids):  # type: ignore[no-untyped-def]
        return []

    def principal(self, subject: Subject) -> PrincipalFacts:
        return PrincipalFacts(subject, True)

    def resource(
        self,
        resource_type: str,
        resource_id: UUID | None,
        environment: str = "default",
        administrative: bool = False,
    ) -> ResourceFacts:
        # Execute the production menu resolution branch. That branch performs no SQL.
        assert resource_type in {kind for kind, _ in MENU_ACTIONS}
        return PostgresPrincipalDirectory.resource(
            cast(PostgresPrincipalDirectory, self),
            resource_type,
            resource_id,
            environment,
            administrative,
        )


class FixtureVerifier:
    def verify(self, bearer: str) -> AuthenticatedExternalIdentity:
        if bearer not in ("synthetic-human", "synthetic-unbound"):
            raise AuthenticationError()
        return AuthenticatedExternalIdentity(
            "https://offline.example.test",
            "known-human" if bearer == "synthetic-human" else "unbound",
        )


def application(
    environment: str = "TEST",
    mode: PlatformAccessMode = PlatformAccessMode.DEVELOPMENT,
) -> tuple[FastAPI, AccessApplication, MemoryRepository]:
    repository, directory = MemoryRepository(environment), MemoryDirectory()
    access = AccessApplication(
        cast(Any, repository),
        cast(Any, directory),
        FixtureVerifier(),
        service(mode),
        environment,
    )
    app = FastAPI()
    app.state.access_application = access
    app.include_router(router)
    app.add_middleware(AccessMiddleware, access=access)
    return app, access, repository


def request(
    app: ASGIApp,
    path: str,
    *,
    body: dict[str, Any] | None = None,
    token: str | None = "synthetic-human",
) -> tuple[int, dict[str, Any]]:
    async def run() -> tuple[int, dict[str, Any]]:
        messages: list[Message] = []
        sent = False

        async def receive() -> Message:
            nonlocal sent
            if sent:
                return {"type": "http.disconnect"}
            sent = True
            return {
                "type": "http.request",
                "body": json.dumps(body).encode() if body else b"",
                "more_body": False,
            }

        async def send(message: Message) -> None:
            messages.append(message)

        headers = [(b"content-type", b"application/json")]
        if token:
            headers.append((b"authorization", ("Bearer " + token).encode()))
        await app(
            {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "POST" if body is not None else "GET",
                "scheme": "https",
                "path": path,
                "raw_path": path.encode(),
                "query_string": b"",
                "root_path": "",
                "headers": headers,
                "server": ("offline.example.test", 443),
                "client": ("127.0.0.1", 1),
            },
            receive,
            send,
        )
        status = next(row["status"] for row in messages if row["type"] == "http.response.start")
        payload = b"".join(
            row.get("body", b"") for row in messages if row["type"] == "http.response.body"
        )
        return status, json.loads(payload)

    return asyncio.run(run())


@pytest.mark.parametrize("environment", ["TEST", "default", "platform", "system"])
def test_authenticated_session_and_all_actual_menu_decisions(environment: str) -> None:
    app, access, repository = application(environment)
    status, session = request(app, "/v1/access/session")
    assert status == 200 and session["subject_type"] == "human"
    with pytest.raises(AuthenticationError):
        access.current_subject()  # The real ContextVar did not leak outside the HTTP request.
    for resource, action in MENU_ACTIONS:
        status, result = request(
            app,
            "/v1/access/decisions",
            body={
                "resource_type": resource,
                "action": action,
            },
        )
        assert status == 200
        assert result["decision"] == "allow"
        assert result["subject_id"] == session["subject_id"]
        assert result["decision_code"] == "development_platform_access"
        assert repository.audits[-1].trace_id == result["trace_id"]
    assert len(repository.audits) == len(MENU_ACTIONS)


@pytest.mark.parametrize("token", [None, "bad-token", "synthetic-unbound"])
def test_development_http_still_requires_verified_bound_identity(token: str | None) -> None:
    app, _, _ = application()
    assert request(app, "/v1/access/session", token=token)[0] == 401
    assert (
        request(
            app,
            "/v1/access/decisions",
            token=token,
            body={
                "resource_type": "menu_models",
                "action": "access",
            },
        )[0]
        == 401
    )


def test_browser_cannot_enable_mode_or_invent_a_grant() -> None:
    app, _, _ = application(mode=PlatformAccessMode.ENFORCED)
    status, result = request(
        app,
        "/v1/access/decisions",
        body={
            "resource_type": "menu_models",
            "action": "access",
        },
    )
    assert status == 200 and result["decision"] == "deny"
    assert (
        request(
            app,
            "/v1/access/decisions",
            body={
                "resource_type": "menu_models",
                "action": "access",
                "development_platform_access": True,
            },
        )[0]
        == 422
    )


def test_factories_require_explicit_development_and_reject_production_leak(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent_platform_api import main

    _, access, _ = application()
    calls: list[dict[str, Any]] = []

    def capture_app(**kwargs: Any) -> FastAPI:
        calls.append(kwargs)
        return FastAPI()

    monkeypatch.setattr(
        main, "build_development_access_application_from_environment", lambda: access
    )
    monkeypatch.setattr(main, "create_app", capture_app)
    with pytest.raises(ValueError, match="explicit_development"):
        main.create_development_app(development_platform_access=False)
    knowledge = (cast(Any, object()),)
    profiles = cast(Any, object())
    main.create_development_app(
        development_platform_access=True,
        knowledge_configurations=knowledge,
        knowledge_profiles=profiles,
    )
    assert calls[-1]["access_application"] is access
    assert calls[-1]["knowledge_configurations"] is knowledge
    assert calls[-1]["knowledge_profiles"] is profiles
    monkeypatch.setattr(main, "build_access_application_from_environment", lambda: access)
    with pytest.raises(ValueError, match="production_requires_enforced_access"):
        main.create_production_app()
    with pytest.raises(TypeError):
        cast(Any, main.create_production_app)(development_platform_access=True)
    access.environment = "PROD"
    with pytest.raises(ValueError, match="development_access_unavailable"):
        main.create_development_app(development_platform_access=True)


def test_environment_does_not_enable_development_mode(monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_platform_api.authorization import configuration

    monkeypatch.setenv("PLATFORM_DEVELOPMENT_ACCESS", "true")
    monkeypatch.setenv("DEVELOPMENT_PLATFORM_ACCESS", "true")
    monkeypatch.setattr(
        configuration,
        "read_bootstrap_configuration_from_environment",
        lambda: configuration.BootstrapConfiguration(
            "fabricated-no-connection", "https://offline.example.test", "TEST"
        ),
    )
    monkeypatch.setattr(
        configuration, "KeycloakIntrospectionVerifier", lambda **kwargs: FixtureVerifier()
    )
    access = configuration.build_access_application_from_environment()
    assert access is not None
    assert access.authorization.platform_access_mode is PlatformAccessMode.ENFORCED
    monkeypatch.setattr(
        configuration,
        "read_bootstrap_configuration_from_environment",
        lambda: configuration.BootstrapConfiguration(
            "fabricated-no-connection", "https://offline.example.test", "PROD"
        ),
    )
    with pytest.raises(ValueError, match="development_prod_forbidden"):
        configuration.build_development_access_application_from_environment()


@pytest.mark.parametrize("mode", list(PlatformAccessMode))
def test_actual_capability_graph_inherits_only_explicit_development_authorization(
    monkeypatch: pytest.MonkeyPatch,
    mode: PlatformAccessMode,
) -> None:
    import psycopg

    from agent_platform_api import main
    from agent_platform_api.integrations.settings import IntegrationSettings

    def forbid_database(*_args: Any, **_kwargs: Any) -> None:
        pytest.fail("composition must not open a database connection")

    monkeypatch.setattr(psycopg, "connect", forbid_database)
    monkeypatch.setenv("PLATFORM_DATABASE_URL", "dbname=offline_fixture")
    monkeypatch.setattr(main, "read_integration_settings", IntegrationSettings)
    _, access, _ = application(mode=mode)
    graph = main.create_app(access_application=access)
    capability = graph.state.capability_services
    evaluator = capability.runtime.authority.authorization
    assert evaluator.platform_access_mode is mode
    assert capability.testing.authority.authorization is evaluator
    assert capability.catalog.authority.authorization is evaluator
    assert capability.discovery_jobs.authority.authorization is evaluator
    if mode is PlatformAccessMode.DEVELOPMENT:
        assert evaluator is access.authorization
        assert evaluator.authorize(context(), (), policy_version=1).allowed
    else:
        assert not evaluator.authorize(context(), (), policy_version=1).allowed


@pytest.mark.parametrize("worker_kind", ["discovery", "capability"])
@pytest.mark.parametrize(
    "enabled,environment,configured,expected",
    [
        (False, "PROD", True, 0),
        (True, "TEST", True, 0),
        (True, "prod", True, 1),
        (True, "TEST", False, 1),
    ],
)
def test_worker_entrypoints_require_explicit_development_and_reject_invalid_targets(
    monkeypatch: pytest.MonkeyPatch,
    worker_kind: str,
    enabled: bool,
    environment: str,
    configured: bool,
    expected: int,
) -> None:
    from agent_platform_api.capability import composition
    from agent_platform_api.integrations import settings
    from agent_platform_api.persistence import capability_test_repository

    monkeypatch.setenv(
        "PLATFORM_DATABASE_URL", "dbname=offline_fixture user=fixture host=offline.example.test"
    )
    monkeypatch.setenv("KEYCLOAK_ISSUER", "https://offline.example.test" if configured else "")
    monkeypatch.setenv("PLATFORM_AUTHORIZATION_ENVIRONMENT", environment)
    monkeypatch.setenv("DEVELOPMENT_PLATFORM_ACCESS", "true")  # Has no activation authority.
    monkeypatch.setattr(settings, "read_integration_settings", settings.IntegrationSettings)
    constructed: list[AuthorizationService | None] = []
    dispatches: list[str] = []
    fixture_id = uuid4()

    def run_discovery() -> tuple[object, ...]:
        dispatches.append("discovery")
        return ()

    def dispatch_test(identifier: UUID) -> SimpleNamespace:
        assert identifier == fixture_id
        dispatches.append("capability")
        return SimpleNamespace(id=fixture_id, state="completed")

    def capture_graph(
        _dsn: str,
        _settings: settings.IntegrationSettings,
        *,
        authorization: AuthorizationService | None = None,
    ) -> SimpleNamespace:
        constructed.append(authorization)
        return SimpleNamespace(
            discovery_jobs=SimpleNamespace(run_once=run_discovery),
            testing=SimpleNamespace(dispatch=dispatch_test),
        )

    monkeypatch.setattr(composition, "build_capability_services", capture_graph)
    monkeypatch.setattr(
        capability_test_repository,
        "PostgresCapabilityTestRepository",
        lambda _dsn: SimpleNamespace(pending=lambda _limit: (SimpleNamespace(id=fixture_id),)),
    )
    module = importlib.import_module(
        "agent_platform_api.integrations.discovery_worker"
        if worker_kind == "discovery"
        else "agent_platform_api.capability.worker"
    )
    assert module.main(["--development-platform-access"] if enabled else []) == expected
    if expected:
        assert constructed == [] and dispatches == []
        return
    assert dispatches == [worker_kind]
    assert len(constructed) == 1
    if enabled:
        evaluator = constructed[0]
        assert evaluator is not None
        assert evaluator.platform_access_mode is PlatformAccessMode.DEVELOPMENT
        assert evaluator.authorize(context(), (), policy_version=1).allowed
        machine = replace(
            context(), principal=PrincipalFacts(Subject(uuid4(), SubjectKind.SERVICE), True)
        )
        assert not evaluator.authorize(machine, (), policy_version=1).allowed
    else:
        assert constructed == [None]


def test_local_cli_requires_explicit_flag_and_forwards_to_closed_child(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from tools.local_acceptance import api

    monkeypatch.setattr(Path, "read_text", lambda *_args, **_kwargs: "{}")
    monkeypatch.setattr(
        api, "parse_local_launch_profile", lambda _: {"resources": {"project": "offline"}}
    )
    monkeypatch.setattr(api, "approval_for_action", lambda *_: None)
    monkeypatch.setattr(
        api, "validate_tls_paths", lambda *_: (Path("fixture-cert"), Path("fixture-key"))
    )
    calls: list[tuple[list[str], dict[str, Any]]] = []

    def capture_child(args: list[str], **kwargs: Any) -> SimpleNamespace:
        calls.append((args, kwargs))
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(subprocess, "run", capture_child)
    args = ["--profile", "fixture", "--certificate", "fixture", "--private-key", "fixture"]
    assert api.main(args + ["--development-platform-access"]) == 2
    assert calls == []
    local = args + ["--local-state", "--operator-record", "fixture"]
    assert api.main(local) == 0
    assert "--development-platform-access" not in calls[-1][0]
    assert api.main(local + ["--development-platform-access"]) == 0
    assert calls[-1][0].count("--development-platform-access") == 1
    assert not any("DEVELOPMENT" in key for key in calls[-1][1]["env"])


def test_local_server_selects_mode_before_service_graph_without_starting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from agent_platform_api import local_credential_server, main

    calls: list[tuple[str, dict[str, Any]]] = []

    def capture_enforced(**kwargs: Any) -> FastAPI:
        calls.append(("enforced", kwargs))
        return FastAPI()

    def capture_development(**kwargs: Any) -> FastAPI:
        calls.append(("development", kwargs))
        return FastAPI()

    monkeypatch.setattr(local_credential_server, "verify_server_tls", lambda *_: 18443)
    monkeypatch.setattr(
        main,
        "create_production_app",
        capture_enforced,
    )
    monkeypatch.setattr(
        main,
        "create_development_app",
        capture_development,
    )
    monkeypatch.setattr(uvicorn, "Config", lambda *args, **kwargs: kwargs)
    monkeypatch.setattr(uvicorn, "Server", lambda config: config)
    local_credential_server.configured_server("fixture", "fixture", "fixture")
    assert calls[-1][0] == "enforced"
    local_credential_server.configured_server(
        "fixture",
        "fixture",
        "fixture",
        development_platform_access=True,
    )
    assert calls[-1][0] == "development"
    assert calls[-1][1]["development_platform_access"] is True
