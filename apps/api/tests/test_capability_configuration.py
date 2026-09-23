import json
from uuid import uuid4

import pytest

from agent_platform_api.integrations.settings import read_integration_settings


def test_operator_settings_are_opt_in_bounded_and_contain_only_credential_references(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLATFORM_CAPABILITY_RUNTIME", raising=False)
    assert read_integration_settings() is None
    monkeypatch.setenv("PLATFORM_CAPABILITY_RUNTIME", "enabled")
    monkeypatch.setenv(
        "PLATFORM_INTEGRATION_SETTINGS",
        json.dumps(
            {
                "network_permits": [
                    {
                        "source_id": str(uuid4()),
                        "environment": "TEST",
                        "host": "127.0.0.1",
                        "port": 55432,
                        "addresses": ["127.0.0.1"],
                        "database": "external_fixture",
                    }
                ],
                "credentials": [
                    {
                        "id": str(uuid4()),
                        "environment": "TEST",
                        "kind": "database_password",
                        "variable": "S4_SYNTHETIC_EXTERNAL_PASSWORD",
                    }
                ],
            }
        ),
    )
    settings = read_integration_settings()
    assert settings is not None and settings.network_permits[0].database == "external_fixture"
    for invalid in (
        '{"credentials":[{"password":"must-not-be-accepted"}]}',
        '{"network_permits":[],"network_permits":[]}',
        '{"unapproved_middleware":"pool"}',
        "[1]",
        "字" * 22000,
    ):
        monkeypatch.setenv("PLATFORM_INTEGRATION_SETTINGS", invalid)
        with pytest.raises(ValueError, match="integration_configuration_invalid"):
            read_integration_settings()


def test_worker_requires_explicit_configuration_without_disclosing_credentials(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from agent_platform_api.capability.worker import main

    monkeypatch.delenv("PLATFORM_CAPABILITY_RUNTIME", raising=False)
    monkeypatch.setenv("PLATFORM_DATABASE_URL", "password=must-never-log-this")
    assert main([]) == 1
    assert (
        capsys.readouterr().out == "FAIL: capability worker unavailable; durable tests retained\n"
    )
    monkeypatch.setenv("PLATFORM_CAPABILITY_RUNTIME", "enabled")
    monkeypatch.setenv("PLATFORM_INTEGRATION_SETTINGS", '{"password":"must-never-log-this"}')
    assert main([]) == 1
    assert "must-never-log-this" not in capsys.readouterr().out
