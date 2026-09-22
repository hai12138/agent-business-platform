from test_identity_api import request

from agent_platform_api.main import app


def test_production_entrypoint_never_exposes_unconfigured_legacy_endpoints() -> None:
    for method, path in (
        ("GET", "/v1/platform-roles"),
        ("POST", "/v1/platform-users"),
        ("GET", "/v1/access/session"),
    ):
        status, body = request(app, method, path)
        assert status == 503
        assert isinstance(body, dict)
        assert body["code"] == "access_unavailable"
    assert request(app, "GET", "/health")[0] == 200


def test_production_openapi_documents_bearer_for_every_versioned_operation() -> None:
    schema = app.openapi()
    assert schema["components"]["securitySchemes"]["PlatformBearer"]["scheme"] == "bearer"
    for path, operations in schema["paths"].items():
        for operation in operations.values():
            if path.startswith("/v1/"):
                assert operation["security"] == [{"PlatformBearer": []}]
            else:
                assert "security" not in operation
