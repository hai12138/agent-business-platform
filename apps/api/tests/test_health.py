from agent_platform_api.main import app, health


def test_health() -> None:
    assert health() == {"status": "ok", "phase": "S0"}
    assert any(getattr(route, "path", None) == "/health" for route in app.routes)
