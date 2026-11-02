"""Socket/DB-free runtime wiring; synthetic identity context is not live admission evidence."""

import socket
import ssl
import sys
from contextlib import nullcontext
from dataclasses import replace
from importlib import import_module
from types import ModuleType
from types import SimpleNamespace as NS
from typing import Any, cast
from unittest.mock import Mock
from uuid import uuid4

import psycopg
import pytest
from fastapi import FastAPI
from pydantic import SecretStr
from test_content_live_rc2 import reference, synthetic_material

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.development import PlatformAccessMode
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.content.configuration import CaptureConfiguredGeneration
from agent_platform_api.content.configuration_service import ConfiguredGenerationService
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.live_runtime import (
    ContentLiveRuntimeConfiguration,
    install_content_live_runtime,
)
from agent_platform_api.content.service import ContentService
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_transport import LocalRc2Target
from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority
from agent_platform_api.model_credentials.repository import PostgresCredentialRepository
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.content_configuration_repository import (
    PostgresConfigurationRepository,
)
from agent_platform_api.persistence.content_repository import PostgresContentRepository
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)


@pytest.fixture(autouse=True)
def no_io(monkeypatch: pytest.MonkeyPatch) -> None:
    def reject(*args: object, **kwargs: object) -> None:
        pytest.fail("offline runtime test attempted database/socket I/O")

    monkeypatch.setattr(psycopg, "connect", reject)
    monkeypatch.setattr(socket, "socket", reject)


@pytest.fixture
def graph() -> NS:
    dsn = "synthetic-dsn-not-a-connection"
    actor = Subject(uuid4(), SubjectKind.HUMAN)
    repository = NS(
        _dsn=dsn, transaction=nullcontext, trust_configuration=lambda: ("TEST", "synthetic-issuer")
    )
    directory = NS(_dsn=dsn, resolve=lambda *args: actor)
    verifier = NS(verify=lambda token: NS(issuer="synthetic-issuer", subject="synthetic-subject"))
    authorization = AuthorizationService(cast(Any, object()))
    access = AccessApplication(
        cast(Any, repository),
        cast(Any, directory),
        cast(Any, verifier),
        authorization,
        environment="TEST",
    )
    content = ContentService(PostgresContentRepository(dsn), access)
    configurations = ConfiguredGenerationService(content, PostgresConfigurationRepository(dsn))
    models = ModelGovernanceService(PostgresModelGovernanceRepository(dsn), access)
    store = Mock(side_effect=AssertionError("credential store accessed during construction"))
    credentials = ModelCredentialService(
        PostgresCredentialRepository(dsn), PlatformCredentialAuthority(access), cast(Any, store)
    )
    app = FastAPI()
    app.state.access_application = access
    app.state.content_service = content
    app.state.configured_generation_service = configurations
    app.state.model_governance = models
    app.state.model_credentials = credentials
    app.state.egress_repository = PostgresEgressRepository(dsn)
    material = synthetic_material()
    token = Mock(return_value=SecretStr("synthetic-no-engine-use"))
    config = ContentLiveRuntimeConfiguration(
        profiles=(material.profile,),
        target=LocalRc2Target(
            "https://localhost:18443",
            material.profile.reference(),
            material.engine_qualification,
            material.egress,
        ),
        resolve_engine_token=token,
        tls_context=ssl.create_default_context(),
    )
    return NS(
        app=app,
        access=access,
        actor=actor,
        config=config,
        content=content,
        configurations=configurations,
        credentials=credentials,
        models=models,
        token=token,
        store=store,
    )


def assert_uninstalled(app: FastAPI) -> None:
    for name in ("content_live_runtime", "content_live_service", "content_live_v2_service"):
        assert not hasattr(app.state, name)


def test_installer_uses_existing_graph_and_keeps_broker_outside_ordinary_api(graph: NS) -> None:
    routes = list(graph.app.routes)
    runtime = install_content_live_runtime(graph.app, graph.config, graph.access)
    c = runtime.composition
    assert runtime.access is graph.access
    assert c.live.configurations is graph.configurations
    assert c.live.content is graph.content
    assert c.issuer.models is graph.models and c.issuer.credentials is graph.credentials
    assert c.issuer.egress is graph.app.state.egress_repository
    assert graph.app.state.content_live_runtime is runtime
    assert graph.app.state.content_live_service is c.commands
    assert graph.app.state.content_live_v2_service is c.publication
    assert graph.app.routes == routes
    assert runtime.broker_app is c.broker_app and runtime.broker_app is not graph.app
    assert [getattr(r, "path", None) for r in runtime.broker_app.routes] == ["/v1/embeddings"]
    assert graph.app.middleware_stack is None
    graph.token.assert_not_called()
    graph.store.assert_not_called()


@pytest.mark.parametrize(
    "change",
    [
        "no-access",
        "foreign-access",
        "prod",
        "development",
        "missing-content",
        "missing-configurations",
        "missing-models",
        "missing-credentials",
        "missing-egress",
        "wrong-content-access",
        "foreign-config-content",
        "wrong-model-access",
        "wrong-credential-authority",
        "wrong-credential-access",
        "wrong-credential-repo",
        "config-db",
        "models-db",
        "credential-db",
        "egress-db",
        "access-db",
        "directory-db",
        "already-started",
    ],
)
def test_installer_rejects_mixed_or_non_enforced_graph_before_state_change(
    graph: NS, change: str
) -> None:
    g = graph
    access = g.access
    if change == "no-access":
        access = None
    elif change == "foreign-access":
        g.app.state.access_application = object()
    elif change == "prod":
        g.access.environment = "PROD"
    elif change == "development":
        g.access.authorization = AuthorizationService(
            cast(Any, object()), platform_access_mode=PlatformAccessMode.DEVELOPMENT
        )
    elif change.startswith("missing-"):
        name = {
            "content": "content_service",
            "configurations": "configured_generation_service",
            "models": "model_governance",
            "credentials": "model_credentials",
            "egress": "egress_repository",
        }[change.removeprefix("missing-")]
        delattr(g.app.state, name)
    elif change == "wrong-content-access":
        g.content.access = object()
    elif change == "foreign-config-content":
        g.configurations.content = ContentService(
            PostgresContentRepository(g.content.repository.dsn), g.access
        )
    elif change == "wrong-model-access":
        g.models.access = object()
    elif change == "wrong-credential-authority":
        g.credentials.authority = object()
    elif change == "wrong-credential-access":
        g.credentials.authority = PlatformCredentialAuthority(cast(Any, object()))
    elif change == "wrong-credential-repo":
        g.credentials.repository = NS(dsn=g.content.repository.dsn)
    elif change == "config-db":
        g.configurations.repository.dsn = "other"
    elif change == "models-db":
        g.models.repository.dsn = "other"
    elif change == "credential-db":
        g.credentials.repository.dsn = "other"
    elif change == "egress-db":
        g.app.state.egress_repository._dsn = "other"
    elif change == "access-db":
        g.access.repository._dsn = "other"
    elif change == "directory-db":
        g.access.directory._dsn = "other"
    else:
        g.app.middleware_stack = object()
    with pytest.raises(ValueError, match="content_live_runtime_configuration"):
        install_content_live_runtime(g.app, g.config, access)
    assert_uninstalled(g.app)
    g.token.assert_not_called()


@pytest.mark.parametrize(
    "name", ["content_live_runtime", "content_live_service", "content_live_v2_service"]
)
def test_installer_never_overwrites_existing_composition(graph: NS, name: str) -> None:
    retained = object()
    setattr(graph.app.state, name, retained)
    with pytest.raises(ValueError, match="content_live_runtime_configuration"):
        install_content_live_runtime(graph.app, graph.config, graph.access)
    assert getattr(graph.app.state, name) is retained
    assert all(
        not hasattr(graph.app.state, other)
        for other in ("content_live_runtime", "content_live_service", "content_live_v2_service")
        if other != name
    )


def test_failed_tls_or_profile_composition_leaves_no_partial_state(graph: NS) -> None:
    invalid = replace(graph.config, profiles=())
    with pytest.raises(ValueError, match="invalid_live_rc2_composition"):
        install_content_live_runtime(graph.app, invalid, graph.access)
    assert_uninstalled(graph.app)
    context = ssl.create_default_context()
    context.check_hostname = False
    with pytest.raises(KnowledgeEngineError, match="rc2_tls_required"):
        install_content_live_runtime(
            graph.app, replace(graph.config, tls_context=context), graph.access
        )
    assert_uninstalled(graph.app)


def test_internal_capture_and_receipt_require_this_authenticated_human(
    graph: NS, monkeypatch: pytest.MonkeyPatch
) -> None:
    g = graph
    runtime = install_content_live_runtime(g.app, g.config, g.access)
    capture, receipt = Mock(return_value=object()), Mock(return_value=object())
    monkeypatch.setattr(g.configurations, "capture", capture)
    monkeypatch.setattr(g.configurations, "receipt", receipt)
    asset, trace, key = uuid4(), uuid4(), uuid4()
    body = CaptureConfiguredGeneration(
        expected_revision=3, configuration=reference(), idempotency_key=key
    )
    with pytest.raises(AuthenticationError):
        runtime.capture(asset, body, trace)
    with pytest.raises(AuthenticationError):
        runtime.capture_receipt(asset, key, trace)
    capture.assert_not_called()
    receipt.assert_not_called()
    with g.access.authenticated("synthetic-token") as actor:
        assert runtime.capture(asset, body, trace) is capture.return_value
        assert runtime.capture_receipt(asset, key, trace) is receipt.return_value
        capture.assert_called_once_with(asset, body, actor, trace)
        receipt.assert_called_once_with(asset, key, actor, trace)
    with pytest.raises(AuthenticationError):
        runtime.capture(asset, body, trace)
    g.token.assert_not_called()


def test_foreign_application_context_and_service_identity_cannot_capture(
    graph: NS, monkeypatch: pytest.MonkeyPatch
) -> None:
    g = graph
    runtime = install_content_live_runtime(g.app, g.config, g.access)
    capture = Mock(return_value=object())
    monkeypatch.setattr(g.configurations, "capture", capture)
    body = CaptureConfiguredGeneration(
        expected_revision=3, configuration=reference(), idempotency_key=uuid4()
    )
    other = AccessApplication(
        g.access.repository, g.access.directory, g.access.verifier, g.access.authorization, "TEST"
    )
    with other.authenticated("synthetic-token"):
        with pytest.raises(AuthenticationError):
            runtime.capture(uuid4(), body, uuid4())
    monkeypatch.setattr(
        g.access.directory, "resolve", lambda *args: Subject(uuid4(), SubjectKind.SERVICE)
    )
    with g.access.authenticated("synthetic-service-token"):
        with pytest.raises(AccessDeniedError):
            runtime.capture(uuid4(), body, uuid4())
        with pytest.raises(AccessDeniedError):
            runtime.capture_receipt(uuid4(), uuid4(), uuid4())
    capture.assert_not_called()


def test_current_capture_denial_propagates_without_legacy_fallback(
    graph: NS, monkeypatch: pytest.MonkeyPatch
) -> None:
    g = graph
    runtime = install_content_live_runtime(g.app, g.config, g.access)
    capture = Mock(side_effect=ContentError("knowledge_configuration_unavailable"))
    monkeypatch.setattr(g.configurations, "capture", capture)
    legacy = Mock(side_effect=AssertionError("legacy capture must not be used"))
    monkeypatch.setattr(g.content, "capture", legacy)
    body = CaptureConfiguredGeneration(
        expected_revision=3, configuration=reference(), idempotency_key=uuid4()
    )
    with g.access.authenticated("synthetic-token"):
        with pytest.raises(ContentError, match="knowledge_configuration_unavailable"):
            runtime.capture(uuid4(), body, uuid4())
    assert capture.call_count == 1
    legacy.assert_not_called()
    g.token.assert_not_called()


@pytest.fixture
def offline_main(graph: NS, monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    # Import-time default app must not discover a developer's database or bootstrap config.
    from agent_platform_api.authorization import configuration as access_configuration

    if "agent_platform_api.main" not in sys.modules:
        original_builder = access_configuration.build_access_application_from_environment
        with monkeypatch.context() as importing:
            importing.delenv("PLATFORM_DATABASE_URL", raising=False)
            importing.setattr(
                access_configuration, "build_access_application_from_environment", lambda: None
            )
            module = import_module("agent_platform_api.main")
        # Restore the real imported callable before each test's reversible patch below.
        cast(Any, module).build_access_application_from_environment = original_builder
    else:
        module = import_module("agent_platform_api.main")
    monkeypatch.setenv("PLATFORM_DATABASE_URL", graph.content.repository.dsn)
    monkeypatch.setenv("CONTENT_FILE_MAX_BYTES", "2097152")
    monkeypatch.setenv("CONTENT_REQUEST_MAX_BYTES", "3145728")
    monkeypatch.setenv("CONTENT_STORED_BYTES_LIMIT", "67108864")
    monkeypatch.setattr(module, "build_access_application_from_environment", lambda: graph.access)
    monkeypatch.setattr(module, "read_bootstrap_configuration_from_environment", lambda: None)
    monkeypatch.setattr(module, "read_integration_settings", lambda: None)
    monkeypatch.setattr(module, "_local_ragflow_token", lambda: None)
    monkeypatch.setattr(module, "build_model_credentials", Mock(return_value=graph.credentials))
    return module


def test_public_production_factory_forwards_configuration_to_real_installer(
    graph: NS, offline_main: ModuleType
) -> None:
    default = offline_main.create_production_app(model_credentials_enabled=True)
    assert_uninstalled(default)
    app = offline_main.create_production_app(
        model_credentials_enabled=True, content_live_runtime=graph.config
    )
    runtime = app.state.content_live_runtime
    assert runtime.access is graph.access is app.state.access_application
    assert runtime.composition.live.content is app.state.content_service
    assert runtime.composition.live.configurations is app.state.configured_generation_service
    assert runtime.composition.live.configurations.content is app.state.content_service
    assert runtime.composition.issuer.models is app.state.model_governance
    assert (
        runtime.composition.issuer.credentials is graph.credentials is app.state.model_credentials
    )
    assert runtime.composition.issuer.egress is app.state.egress_repository
    assert app.state.content_live_service is runtime.composition.commands
    assert app.state.content_live_v2_service is runtime.composition.publication
    assert [(getattr(r, "path", None), getattr(r, "methods", None)) for r in app.routes] == [
        (getattr(r, "path", None), getattr(r, "methods", None)) for r in default.routes
    ]
    assert "/v1/embeddings" not in [getattr(r, "path", None) for r in app.routes]
    assert runtime.broker_app is not app and app.middleware_stack is None
    offline_main.build_model_credentials.assert_called_with(
        graph.content.repository.dsn,
        graph.access,
        worker_processes=1,
        reload_enabled=False,
        reveal_enabled=False,
    )
    graph.token.assert_not_called()
    graph.store.assert_not_called()


def test_default_production_factory_does_not_construct_runtime_or_credentials(
    graph: NS, offline_main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    installer = Mock(side_effect=AssertionError("default runtime must remain absent"))
    monkeypatch.setattr(offline_main, "install_content_live_runtime", installer)
    app = offline_main.create_production_app()
    assert_uninstalled(app)
    assert not hasattr(app.state, "model_credentials")
    assert "/v1/embeddings" not in [getattr(r, "path", None) for r in app.routes]
    installer.assert_not_called()
    offline_main.build_model_credentials.assert_not_called()
    graph.token.assert_not_called()
    graph.store.assert_not_called()


def test_production_runtime_opt_in_requires_real_credential_service(
    graph: NS, offline_main: ModuleType
) -> None:
    with pytest.raises(ValueError, match="content_live_runtime_configuration"):
        offline_main.create_production_app(content_live_runtime=graph.config)
    offline_main.build_model_credentials.assert_not_called()
    graph.token.assert_not_called()
    graph.store.assert_not_called()


def test_production_factory_rejects_development_authorization_before_runtime_construction(
    graph: NS, offline_main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    graph.access.authorization = AuthorizationService(
        cast(Any, object()), platform_access_mode=PlatformAccessMode.DEVELOPMENT
    )
    installer = Mock(side_effect=AssertionError("development must not reach live installer"))
    monkeypatch.setattr(offline_main, "install_content_live_runtime", installer)
    with pytest.raises(ValueError, match="production_requires_enforced_access"):
        offline_main.create_production_app(
            model_credentials_enabled=True, content_live_runtime=graph.config
        )
    installer.assert_not_called()
    offline_main.build_model_credentials.assert_not_called()
    graph.token.assert_not_called()


def test_development_factory_has_no_live_runtime_opt_in(
    graph: NS, offline_main: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    build = Mock(side_effect=AssertionError("unsupported opt-in must not bootstrap development"))
    monkeypatch.setattr(
        offline_main, "build_development_access_application_from_environment", build
    )
    with pytest.raises(TypeError, match="content_live_runtime"):
        offline_main.create_development_app(
            development_platform_access=True, content_live_runtime=graph.config
        )
    build.assert_not_called()
    graph.token.assert_not_called()
