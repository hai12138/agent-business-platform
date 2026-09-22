from uuid import uuid4

import pytest
from test_access_configuration import configure_synthetic_environment

from agent_platform_api.authentication import AuthenticationError
from agent_platform_api.authorization.configuration import build_access_application_from_environment
from agent_platform_api.authorization.machine import MachineAdministration
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory


@pytest.mark.parametrize(
    "operation", ["bindings", "bind", "unbind", "assignments", "assign", "revoke"]
)
def test_machine_administration_requires_verified_context_before_repository_access(
    monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    configure_synthetic_environment(monkeypatch)
    access = build_access_application_from_environment()
    assert access is not None
    administration = MachineAdministration(access, PostgresMachineDirectory("not-a-dsn"))
    service_id, child_id = uuid4(), uuid4()
    with pytest.raises(AuthenticationError):
        if operation == "bindings":
            administration.list_bindings(service_id)
        elif operation == "bind":
            administration.bind(service_id, "https://issuer.example.test", "machine")
        elif operation == "unbind":
            administration.unbind(service_id, child_id)
        elif operation == "assignments":
            administration.list_assignments(service_id)
        elif operation == "assign":
            administration.assign_role(service_id, child_id)
        else:
            administration.revoke_assignment(service_id, child_id)
