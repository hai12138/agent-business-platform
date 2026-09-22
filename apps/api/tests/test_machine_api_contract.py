from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from pydantic import ValidationError
from test_access_configuration import configure_synthetic_environment
from test_identity_api import request

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.configuration import build_access_application_from_environment
from agent_platform_api.authorization.machine import MachineAdministration
from agent_platform_api.authorization.machine_api import (
    ServiceBindingCreate,
    ServiceRoleAssignmentCreate,
    router,
)
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory


def test_machine_contract_accepts_only_external_key_or_business_role_selector() -> None:
    binding = {"issuer": "https://issuer.example.test", "subject": "worker"}
    assignment = {"role_id": str(uuid4())}
    assert ServiceBindingCreate.model_validate(binding).subject == "worker"
    assert ServiceRoleAssignmentCreate.model_validate(assignment).role_id == UUID(
        assignment["role_id"]
    )
    for field, value in (
        ("actor_id", str(uuid4())),
        ("platform_user_id", str(uuid4())),
        ("service_identity_id", str(uuid4())),
        ("roles", []),
        ("environment", "production"),
        ("owner", str(uuid4())),
        ("id", str(uuid4())),
        ("status", "enabled"),
    ):
        with pytest.raises(ValidationError):
            ServiceBindingCreate.model_validate({**binding, field: value})
        with pytest.raises(ValidationError):
            ServiceRoleAssignmentCreate.model_validate({**assignment, field: value})


def test_machine_api_schema_keeps_typed_identity_separate_and_has_no_bootstrap() -> None:
    app = FastAPI()
    app.include_router(router)
    schema = app.openapi()
    root = "/v1/service-identities/{service_identity_id}"
    assert set(schema["paths"]) == {
        root + "/identity-bindings",
        root + "/identity-bindings/{binding_id}",
        root + "/business-role-assignments",
        root + "/business-role-assignments/{assignment_id}",
    }
    for name in ("ServiceBindingCreate", "ServiceRoleAssignmentCreate"):
        assert schema["components"]["schemas"][name]["additionalProperties"] is False
    for name in ("ServiceBindingResponse", "ServiceAssignmentResponse"):
        properties = schema["components"]["schemas"][name]["properties"]
        assert "service_identity_id" in properties and "platform_user_id" not in properties


@pytest.mark.parametrize("collection", ["identity-bindings", "business-role-assignments"])
def test_machine_api_missing_service_is_unavailable(collection: str) -> None:
    app = FastAPI()
    app.include_router(router)
    assert request(app, "GET", f"/v1/service-identities/{uuid4()}/{collection}")[0] == 503


@pytest.mark.parametrize("collection", ["identity-bindings", "business-role-assignments"])
def test_machine_api_configured_service_without_authenticated_context_is_rejected(
    monkeypatch: pytest.MonkeyPatch, collection: str
) -> None:
    configure_synthetic_environment(monkeypatch)
    access = build_access_application_from_environment()
    assert access is not None
    app = FastAPI()
    app.state.machine_administration = MachineAdministration(
        access, PostgresMachineDirectory("not-a-dsn")
    )
    app.include_router(router)
    with pytest.raises(AuthenticationError):
        request(app, "GET", f"/v1/service-identities/{uuid4()}/{collection}")
