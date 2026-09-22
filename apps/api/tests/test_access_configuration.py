import pytest

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.configuration import build_access_application_from_environment

REQUIRED_ENV = (
    "PLATFORM_DATABASE_URL",
    "KEYCLOAK_ISSUER",
    "KEYCLOAK_AUDIENCE",
    "KEYCLOAK_INTROSPECTION_CLIENT_ID",
    "KEYCLOAK_INTROSPECTION_CLIENT_SECRET",
)


def test_missing_security_configuration_has_no_application_or_fallback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for variable in REQUIRED_ENV:
        monkeypatch.delenv(variable, raising=False)

    assert build_access_application_from_environment() is None


def configure_synthetic_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    values = {
        "PLATFORM_DATABASE_URL": "postgresql://synthetic:synthetic@127.0.0.1:1/synthetic",
        "KEYCLOAK_ISSUER": "https://issuer.example.test/realms/synthetic",
        "KEYCLOAK_AUDIENCE": "platform-api",
        "KEYCLOAK_INTROSPECTION_CLIENT_ID": "synthetic-introspection",
        "KEYCLOAK_INTROSPECTION_CLIENT_SECRET": "synthetic-client-secret",
    }
    for key, value in values.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("PLATFORM_AUTHORIZATION_ENVIRONMENT", raising=False)
    monkeypatch.delenv("KEYCLOAK_INTROSPECTION_TIMEOUT_SECONDS", raising=False)


def test_complete_configuration_builds_real_application_without_network_or_identity(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_synthetic_environment(monkeypatch)
    application = build_access_application_from_environment()

    assert isinstance(application, AccessApplication)
    assert application.environment == "default"
    with pytest.raises(AuthenticationError):
        application.current_subject()


@pytest.mark.parametrize("missing", REQUIRED_ENV)
def test_partial_configuration_cannot_create_an_application(
    monkeypatch: pytest.MonkeyPatch,
    missing: str,
) -> None:
    configure_synthetic_environment(monkeypatch)
    monkeypatch.delenv(missing)
    assert build_access_application_from_environment() is None


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("PLATFORM_DATABASE_URL", "invalid-dsn"),
        ("PLATFORM_DATABASE_URL", "dbname=synthetic"),
        ("KEYCLOAK_ISSUER", "http://127.0.0.1:8080/realms/test"),
        ("KEYCLOAK_ISSUER", "https://untrusted.example/path?override=endpoint"),
        ("KEYCLOAK_AUDIENCE", ""),
        ("KEYCLOAK_INTROSPECTION_CLIENT_SECRET", ""),
        ("KEYCLOAK_INTROSPECTION_TIMEOUT_SECONDS", "nan"),
        ("KEYCLOAK_INTROSPECTION_TIMEOUT_SECONDS", "0"),
        ("KEYCLOAK_INTROSPECTION_TIMEOUT_SECONDS", "31"),
        ("KEYCLOAK_INTROSPECTION_TIMEOUT_SECONDS", "not-a-duration"),
        ("PLATFORM_AUTHORIZATION_ENVIRONMENT", ""),
        ("PLATFORM_AUTHORIZATION_ENVIRONMENT", " default "),
        ("PLATFORM_AUTHORIZATION_ENVIRONMENT", "x" * 65),
    ],
)
def test_invalid_configuration_fails_closed_without_exposing_values(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    variable: str,
    value: str,
) -> None:
    configure_synthetic_environment(monkeypatch)
    monkeypatch.setenv(variable, value)
    assert build_access_application_from_environment() is None
    assert capsys.readouterr() == ("", "")


def test_no_environment_flag_turns_off_authentication_or_enables_http(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    configure_synthetic_environment(monkeypatch)
    monkeypatch.setenv("AUTHORIZATION_DISABLED", "true")
    monkeypatch.setenv("ALLOW_LOOPBACK_HTTP", "true")
    monkeypatch.setenv("PLATFORM_AUTHORIZATION_ENVIRONMENT", "production")
    application = build_access_application_from_environment()
    assert application is not None and application.environment == "production"
    with pytest.raises(AuthenticationError):
        application.session()
    monkeypatch.setenv("KEYCLOAK_ISSUER", "http://127.0.0.1:8080/realms/test")
    assert build_access_application_from_environment() is None
