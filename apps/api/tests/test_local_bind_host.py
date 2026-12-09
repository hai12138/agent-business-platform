import pytest

from agent_platform_api.local_credential_server import bind_host


def test_loopback_by_default_and_overridable_for_the_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLATFORM_BIND_HOST", raising=False)
    assert bind_host() == "127.0.0.1"
    monkeypatch.setenv("PLATFORM_BIND_HOST", "0.0.0.0")
    assert bind_host() == "0.0.0.0"
