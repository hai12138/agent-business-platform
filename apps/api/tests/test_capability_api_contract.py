from agent_platform_api.main import app


def test_s4_openapi_separates_governance_intents_from_signed_runtime_callbacks() -> None:
    schema = app.openapi()
    paths = schema["paths"]
    assert paths["/v1/data-sources"]["post"]["security"] == [{"PlatformBearer": []}]
    assert "202" in paths[
        "/v1/enterprise-capabilities/{capability_id}/versions/{version}/tests"
    ]["post"]["responses"]
    for path, expected in (
        ("/v1/capability-tests/{run_id}/event", "CandidateTestEvent"),
        ("/v1/capability-invocations/{invocation_id}/callbacks", "CallbackEvent"),
    ):
        operation = paths[path]["post"]
        assert operation["security"] == [{"PlatformBearer": []}]
        assert operation["requestBody"]["content"]["application/json"]["schema"]["$ref"] == (
            "#/components/schemas/" + expected
        )
        headers = {p["name"] for p in operation["parameters"] if p["in"] == "header"}
        assert headers == {"x-event-timestamp", "x-event-signature"}
    models = schema["components"]["schemas"]
    assert "invocation_id" not in models["CandidateTestEvent"]["properties"]
    assert "test_run_id" not in models["CallbackEvent"]["properties"]
    for model in ("DetectCapability", "CreateSource", "PrepareTest"):
        assert models[model]["additionalProperties"] is False
        assert "actor_id" not in models[model]["properties"]
    assert all(not path.endswith("/dispatch") for path in paths if "capability" in path)
    for path in (
        "/v1/data-sources/{source_id}/discovery/requests/{request_id}",
        "/v1/enterprise-capabilities/{capability_id}/versions/{version}/test-requests/{request_id}",
    ):
        assert set(paths[path]) == {"get"}
        assert paths[path]["get"]["security"] == [{"PlatformBearer": []}]
        assert "requestBody" not in paths[path]["get"]
