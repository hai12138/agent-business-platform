"""Socketless launcher checks; no real certificates, keys, identities or services."""

import ssl
from pathlib import Path
from typing import Any

import pytest
from test_model_credential_ingress import assert_private, request

from agent_platform_api import local_credential_server as launcher
from agent_platform_api import main


@pytest.mark.parametrize("empty", [False, True])
def test_tls_key_logging_denied_before_context_or_key_read(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, empty: bool
) -> None:
    target = tmp_path / "must-not-exist"
    monkeypatch.setenv("SSLKEYLOGFILE", "" if empty else str(target))

    def forbidden(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("TLS/application assembled with key logging enabled")

    monkeypatch.setattr(ssl, "SSLContext", forbidden)
    monkeypatch.setattr(main, "create_production_app", forbidden)
    with pytest.raises(ValueError, match="tls_key_logging_denied"):
        launcher.configured_server("https://localhost:19444", "unused", "unused")
    assert not target.exists()


def test_factory_health_openapi_and_default_credentials_are_instance_local() -> None:
    application = main.create_production_app()
    status, body, _, _ = request(
        application, path="/health", method="GET", token=None, chunks=(b"",)
    )
    assert status == 200 and body == {"status": "ok", "phase": "S0"}
    assert not hasattr(application.state, "model_credentials")
    assert "PlatformBearer" in application.openapi()["components"]["securitySchemes"]
    status, _, headers, _ = request(application)
    assert status == 503
    assert_private(headers)


def test_tls_failure_precedes_application_assembly(monkeypatch: pytest.MonkeyPatch) -> None:
    def failed(*args: object) -> int:
        raise ValueError("synthetic TLS failure")

    def forbidden(**kwargs: object) -> None:
        pytest.fail("application constructed before verified TLS")

    monkeypatch.setattr(launcher, "verify_server_tls", failed)
    monkeypatch.setattr(main, "create_production_app", forbidden)
    with pytest.raises(ValueError, match="synthetic TLS failure"):
        launcher.configured_server("https://test.invalid:8443", "unused", "unused")


def test_reveal_opt_in_requires_persistent_store_before_tls(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def forbidden(*args: object) -> int:
        pytest.fail("TLS checked before persistent reveal prerequisite")

    monkeypatch.setattr(launcher, "verify_server_tls", forbidden)
    with pytest.raises(ValueError, match="persistent_credentials_required_for_reveal"):
        launcher.configured_server(
            "https://localhost:19444", "unused", "unused",
            model_credential_reveal_enabled=True,
        )


def test_server_is_one_loopback_process_even_with_worker_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    application = main.create_app()
    calls: list[dict[str, Any]] = []

    def factory(**kwargs: Any) -> Any:
        calls.append(kwargs)
        return application

    monkeypatch.setenv("WEB_CONCURRENCY", "8")
    monkeypatch.setattr(launcher, "verify_server_tls", lambda *args: 18443)
    monkeypatch.setattr(main, "create_production_app", factory)
    server = launcher.configured_server(
        "https://test.invalid:18443", "synthetic-cert", "synthetic-key"
    )
    config = server.config
    assert calls == [
        {
            "model_credentials_enabled": True,
            "agent_runtime_management_enabled": True,
            "provider_runtime": None,
            "workflow_runtime": None,
            "model_credential_reveal_enabled": False,
        }
    ]
    assert config.app is application
    assert (config.host, config.port, config.workers, config.reload) == (
        "127.0.0.1",
        18443,
        1,
        False,
    )
    assert not config.proxy_headers and config.forwarded_allow_ips == ""
    assert not config.access_log and config.log_level == "warning"
    assert (config.ssl_certfile, config.ssl_keyfile) == ("synthetic-cert", "synthetic-key")
    assert not server.started


@pytest.mark.parametrize(
    "origin",
    [
        "http://test.invalid:8443",
        "https://test.invalid",
        "https://test.invalid:443",
        "https://user@test.invalid:8443",
        "https://test.invalid:8443/",
        "https://test.invalid:8443?",
        "https://test.invalid:8443#",
        "https://test.invalid:8443\\escape",
    ],
)
def test_unsafe_origin_rejected_before_certificate_read(
    origin: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def forbidden(*args: object, **kwargs: object) -> None:
        pytest.fail("TLS context should not be created")

    monkeypatch.setattr(ssl, "SSLContext", forbidden)
    with pytest.raises(ValueError):
        launcher.verify_server_tls(origin, "unused", "unused")


def test_explicit_synthetic_runtime_is_forwarded_without_starting_server(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    from test_analyst_provider_postgres import AnalystSynthetic

    from agent_platform_api.provider_execution.runtime import ProviderRuntimeConfiguration
    from agent_platform_api.provider_execution.snapshot import OperatorSnapshotReader

    config = ProviderRuntimeConfiguration(
        "synthetic-unused",
        OperatorSnapshotReader(tmp_path.resolve() / "dispatch.json", "synthetic_local"),
        AnalystSynthetic(),
    )
    app = main.create_app()
    calls: list[dict[str, Any]] = []

    def factory(**kwargs: Any) -> Any:
        calls.append(kwargs)
        return app

    monkeypatch.setattr(launcher, "verify_server_tls", lambda *args: 18443)
    monkeypatch.setattr(main, "create_production_app", factory)
    server = launcher.configured_server(
        "https://test.invalid:18443", "unused", "unused", provider_runtime=config
    )
    assert calls == [
        {
            "model_credentials_enabled": True,
            "provider_runtime": config,
            "agent_runtime_management_enabled": True,
            "workflow_runtime": None,
            "model_credential_reveal_enabled": False,
        }
    ]
    assert not server.started and server.config.workers == 1 and server.config.reload is False


def test_explicit_workflow_runtime_keeps_verified_single_process_start_boundary(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from workflow_lifecycle_fixtures import LifecycleEngine, configuration

    engine = LifecycleEngine()
    workflow = configuration("synthetic-unused", engine)
    calls: list[dict[str, Any]] = []
    app = main.create_app()

    def factory(**kwargs: Any) -> Any:
        calls.append(kwargs)
        return app

    monkeypatch.setattr(launcher, "verify_server_tls", lambda *args: 18443)
    monkeypatch.setattr(main, "create_production_app", factory)
    server = launcher.configured_server(
        "https://test.invalid:18443", "unused", "unused", workflow_runtime=workflow
    )
    assert calls[0]["workflow_runtime"] is workflow
    assert calls[0]["provider_runtime"] is None
    assert not server.started and engine.health_calls == engine.deploys == 0
    assert server.config.app is app and server.config.workers == 1
    assert server.config.reload is False and not server.config.proxy_headers


@pytest.mark.parametrize(
    "invalid", ("absent", "PROD", "default", "database", "directory", "ambiguous")
)
def test_management_opt_in_rejects_untrusted_or_mixed_graphs_before_io(
    monkeypatch: pytest.MonkeyPatch,
    invalid: str,
) -> None:
    from test_access_http import SyntheticVerifier

    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
    from agent_platform_api.authorization.service import AuthorizationService
    from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
    from agent_platform_api.persistence.access_repository import PostgresAccessRepository

    dsn = "postgresql://composition-only.invalid/synthetic"
    monkeypatch.setenv("PLATFORM_DATABASE_URL", dsn)
    access = AccessApplication(
        PostgresAccessRepository("different" if invalid == "database" else dsn),
        PostgresPrincipalDirectory("different" if invalid == "directory" else dsn),
        SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
        environment=invalid if invalid in ("PROD", "default") else "TEST",
    )
    with pytest.raises(ValueError, match="one authenticated TEST database graph"):
        main.create_app(
            access_application=None if invalid == "absent" else access,
            agent_runtime_management_enabled=True,
            agent_runtime_services=object() if invalid == "ambiguous" else None,  # type: ignore[arg-type]
        )
