"""HTTP registration/closed contracts only; positive authorization requires isolated PG."""

from uuid import uuid4

import pytest
from test_access_http import access_request

from agent_platform_api.main import create_app


def test_runtime_administration_routes_fail_closed_without_composition(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    app = create_app()
    identifier = str(uuid4())
    base = f"/v1/agent-runtime-configurations/{identifier}"
    for method, url, body in (
        ("POST", base + "/tests", {}),
        ("GET", base + "/availability", None),
        ("POST", base + "/deploy", {}),
        ("POST", base + "/disable", {}),
        ("GET", f"/v1/agents/{identifier}/versions/{identifier}/runtime-configuration", None),
        ("GET", "/v1/business-capability-publications", None),
        ("GET", "/v1/agent-runtime-entries", None),
        ("GET", "/v1/agent-runtime-tests/" + identifier, None),
        ("GET", f"/v1/conversations/{identifier}/turns/{identifier}/operations", None),
    ):
        assert access_request(app, method, url, body)[0] == 503
    schema = app.openapi()
    assert schema["paths"][base.replace(identifier, "{identifier}") + "/tests"]["post"][
        "responses"
    ].get("202") is not None
    for name in (
        "AgentRuntimeTestRequest",
        "AgentRuntimeDeployRequest",
        "AgentRuntimeDisableRequest",
    ):
        definition = schema["components"]["schemas"][name]
        assert definition["additionalProperties"] is False
        assert not {"passed", "enabled", "actor_id", "result", "worker"}.intersection(
            definition["properties"]
        )
    entry = schema["components"]["schemas"]["AgentRuntimeEntryItem"]
    assert entry["additionalProperties"] is False
    assert not {"instruction", "policy", "grants", "context", "model_policy"}.intersection(
        entry["properties"]
    )
