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
        ("POST", base + "/routing-evaluations", {}),
        ("GET", base + "/routing-evaluations", None),
        ("GET", "/v1/routing-evaluations/" + identifier, None),
        ("POST", base + "/routing-case-generations", {}),
        ("GET", base + "/routing-case-generations", None),
        ("GET", "/v1/routing-case-generations/" + identifier, None),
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
    my_work = schema["paths"][
        "/v1/agent-runtime-configurations/{configuration_id}/my-work"
    ]["get"]
    required = {p["name"] for p in my_work["parameters"] if p["required"]}
    assert required == {"configuration_id", "channel", "kind"}
    assert {p["name"] for p in my_work["parameters"]} == {
        "configuration_id", "channel", "kind", "after_id"
    }
    response = my_work["responses"]["200"]["content"]["application/json"]["schema"]
    assert response["discriminator"]["propertyName"] == "kind"
    assert set(response["discriminator"]["mapping"]) == {"tasks", "instances"}
    for name in ("AgentTaskPage", "AgentInstancePage"):
        definition = schema["components"]["schemas"][name]
        assert definition["additionalProperties"] is False
        assert set(definition["properties"]) == {
            "configuration_id", "configuration_revision", "agent_id", "agent_version_id",
            "agent_hash", "kind", "page",
        }
    assert access_request(app, "GET", base + "/my-work")[0] == 503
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
