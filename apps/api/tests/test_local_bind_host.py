import pytest

from agent_platform_api.local_credential_server import bind_host


def test_loopback_by_default_and_overridable_for_the_container(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLATFORM_BIND_HOST", raising=False)
    assert bind_host() == "127.0.0.1"
    monkeypatch.setenv("PLATFORM_BIND_HOST", "0.0.0.0")
    assert bind_host() == "0.0.0.0"


def test_the_agent_session_host_launcher_comes_from_the_container_environment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from pathlib import Path

    from agent_platform_api.agent.agent_session_host import (
        SANDBOX_EXEC,
        AgentSessionArtifact,
        AgentSessionHost,
    )

    artifact = AgentSessionArtifact(Path("/n"), Path("/b"), "0" * 64, Path("/p"), "0" * 64)
    monkeypatch.delenv("PLATFORM_SANDBOX_EXEC", raising=False)
    assert AgentSessionHost(artifact).launcher == SANDBOX_EXEC
    monkeypatch.setenv("PLATFORM_SANDBOX_EXEC", "/usr/local/bin/abp-sandbox-exec")
    assert AgentSessionHost(artifact).launcher == "/usr/local/bin/abp-sandbox-exec"
    assert AgentSessionHost(artifact, launcher="/x").launcher == "/x"
