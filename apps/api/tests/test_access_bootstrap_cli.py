import os
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

import pytest
from test_access_configuration import configure_synthetic_environment

from agent_platform_api.authorization.bootstrap import main


def test_operator_must_explicitly_nominate_a_platform_user(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main([]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--platform-user-id" in captured.err


@pytest.mark.parametrize(
    "arguments",
    [
        ["--platform-user-id", "not-a-uuid"],
        ["--platform-user-id"],
        ["--client-secret", "synthetic-secret-never-print"],
        ["--platform-user-id", str(uuid4()), "--dsn", "synthetic-secret-never-print"],
    ],
)
def test_cli_rejects_invalid_and_secret_override_arguments_without_echo(
    capsys: pytest.CaptureFixture[str], arguments: list[str]
) -> None:
    assert main(arguments) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Supply exactly --platform-user-id UUID; use --help for usage.\n"


@pytest.mark.parametrize(
    ("variable", "value"),
    [
        ("PLATFORM_DATABASE_URL", ""),
        ("PLATFORM_DATABASE_URL", "dbname=implicit-target"),
        ("KEYCLOAK_ISSUER", ""),
        ("KEYCLOAK_ISSUER", "http://127.0.0.1:8080/realms/test"),
        ("PLATFORM_AUTHORIZATION_ENVIRONMENT", " padded "),
    ],
)
def test_cli_requires_explicit_valid_operator_environment(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    variable: str,
    value: str,
) -> None:
    configure_synthetic_environment(monkeypatch)
    monkeypatch.setenv(variable, value)
    assert main(["--platform-user-id", str(uuid4())]) == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == "Explicit valid database, trusted issuer and environment are required.\n"


def test_cli_connection_failure_does_not_leak_credentials_or_claim_commit_outcome(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    configure_synthetic_environment(monkeypatch)
    monkeypatch.setenv(
        "PLATFORM_DATABASE_URL",
        "host=127.0.0.1 port=1 dbname=synthetic user=synthetic "
        "password=synthetic-secret-never-print connect_timeout=1",
    )
    assert main(["--platform-user-id", str(uuid4())]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert captured.err == (
        "Access initialization was not confirmed. Inspect the persisted state before retrying.\n"
    )


def test_python_module_help_does_not_initialize_or_require_credentials() -> None:
    result = subprocess.run(
        [sys.executable, "-m", "agent_platform_api.authorization.bootstrap", "--help"],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
        cwd=Path(__file__).resolve().parents[1],
        env={"SystemRoot": os.environ["SystemRoot"]} if os.name == "nt" else {},
    )
    assert result.returncode == 0
    assert "--platform-user-id" in result.stdout
    assert result.stderr == ""
