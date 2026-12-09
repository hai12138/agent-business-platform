"""install_visitor_access: off without its key or graph, on (routes + policies) with both."""

from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi import FastAPI

from agent_platform_api.agent.conversation import ConversationService
from agent_platform_api.agent.turn import ConversationTurns
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.release_governance.service import ReleaseService
from agent_platform_api.visitor import scope
from agent_platform_api.visitor.api import install_visitor_access
from agent_platform_api.visitor.cookie import KEY_ENV, generate_key_file


def graph() -> FastAPI:
    app = FastAPI()
    app.state.access_application = Mock(spec=AccessApplication)
    app.state.release_service = Mock(spec=ReleaseService)
    conversations = Mock(spec=ConversationService)
    conversations.entry = Mock()
    app.state.conversation_service = conversations
    app.state.conversation_turns = Mock(spec=ConversationTurns)
    return app


def paths(app: FastAPI) -> set[str]:
    return set(app.openapi()["paths"])


def test_visitor_routes_and_policies_are_installed_only_with_key_and_graph(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(KEY_ENV, raising=False)
    monkeypatch.setattr(scope, "TURN_SCOPE", None)
    monkeypatch.setattr("agent_platform_api.visitor.api.discover_key_file", lambda *a, **k: None)
    off = graph()
    install_visitor_access(off, "postgresql://unused")
    assert "/v1/visit/{link}" not in paths(off) and not hasattr(off.state, "visitor_runtime")

    key = tmp_path / "cookie.key"
    generate_key_file(key)
    monkeypatch.setattr("agent_platform_api.visitor.api.discover_key_file", lambda *a, **k: key)
    on = graph()
    install_visitor_access(on, "postgresql://unused")
    assert "/v1/visit/{link}" in paths(on)
    assert on.state.conversation_service.entry.visitor_policy is not None
    assert on.state.release_service.visitor_policy is not None
    assert scope.TURN_SCOPE is not None

    incomplete = graph()
    del incomplete.state.release_service
    install_visitor_access(incomplete, "postgresql://unused")
    assert "/v1/visit/{link}" not in paths(incomplete)
