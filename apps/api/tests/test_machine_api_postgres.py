from dataclasses import dataclass
from typing import cast
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authorization.domain import (
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.machine import MachineAdministration
from agent_platform_api.identity.domain import BindingStatus, LifecycleStatus
from agent_platform_api.main import create_app
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_machine import PostgresMachineDirectory
from agent_platform_api.persistence.role_repository import PostgresBusinessRoleRepository
from agent_platform_api.role.domain import AssignmentStatus
from agent_platform_api.role.service import BusinessRoleService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@dataclass(frozen=True)
class MachineHttp:
    app: FastAPI
    repository: PostgresMachineDirectory
    service_id: UUID
    other_id: UUID
    business_role_id: UUID
    binding_id: UUID
    assignment_id: UUID


@pytest.fixture
def machine_http(database: str, secured: SecuredHttp) -> MachineHttp:
    repository = PostgresMachineDirectory(database)
    service = secured.identities.create_service_identity(name="Synthetic worker")
    other = secured.identities.create_service_identity(name="Other worker")
    roles = BusinessRoleService(PostgresBusinessRoleRepository(database))
    role = roles.create_role(code="worker-role", name="Worker")
    binding = repository.bind(service.id, "https://http.example.test", "worker", secured.admin_id)
    assignment = repository.assign_role(service.id, role.id, secured.admin_id)
    app = create_app(
        secured.identities,
        secured.organizations,
        secured.roles,
        roles,
        access_application=secured.access,
        machine_administration=MachineAdministration(secured.access, repository),
    )
    return MachineHttp(app, repository, service.id, other.id, role.id, binding.id, assignment.id)


def test_http_machine_binding_uses_service_identity_and_preserves_unbound_history(
    database: str, machine_http: MachineHttp
) -> None:
    path = f"/v1/service-identities/{machine_http.service_id}/identity-bindings"
    headers = bearer("admin-token")
    status, body = access_request(
        machine_http.app,
        "POST",
        path,
        {"issuer": "https://http.example.test", "subject": "second-worker"},
        headers,
    )
    assert status == 201
    binding = cast(dict[str, object], body)
    assert binding["service_identity_id"] == str(machine_http.service_id)
    assert "platform_user_id" not in binding
    assert PostgresPrincipalDirectory(database).resolve(
        "https://http.example.test", "second-worker"
    ) == Subject(machine_http.service_id, SubjectKind.SERVICE)
    status, body = access_request(machine_http.app, "GET", path, headers=headers)
    assert status == 200 and len(cast(list[object], body)) == 2
    status, body = access_request(
        machine_http.app, "DELETE", path + f"/{binding['id']}", headers=headers
    )
    assert status == 200 and cast(dict[str, object], body)["status"] == "unbound"
    history = machine_http.repository.list_bindings(machine_http.service_id)
    assert len(history) == 2 and history[-1].status is BindingStatus.UNBOUND
    assert history[-1].id == UUID(cast(str, binding["id"]))
    assert (
        PostgresPrincipalDirectory(database).resolve("https://http.example.test", "second-worker")
        is None
    )


def test_http_machine_assignments_only_accept_business_roles_and_retain_revoked_history(
    machine_http: MachineHttp, secured: SecuredHttp
) -> None:
    path = f"/v1/service-identities/{machine_http.other_id}/business-role-assignments"
    headers = bearer("admin-token")
    platform_role = secured.roles.create_role(code="not-machine-authority", name="Platform")
    assert (
        access_request(machine_http.app, "POST", path, {"role_id": str(platform_role.id)}, headers)[
            0
        ]
        == 409
    )
    status, body = access_request(
        machine_http.app, "POST", path, {"role_id": str(machine_http.business_role_id)}, headers
    )
    assert status == 201
    assignment = cast(dict[str, object], body)
    assert assignment["service_identity_id"] == str(machine_http.other_id)
    assert access_request(machine_http.app, "GET", path, headers=headers) == (200, [assignment])
    status, body = access_request(
        machine_http.app, "DELETE", path + f"/{assignment['id']}", headers=headers
    )
    assert status == 200 and cast(dict[str, object], body)["status"] == "disabled"
    history = machine_http.repository.list_assignments(machine_http.other_id)
    assert len(history) == 1 and history[0].status is AssignmentStatus.DISABLED
    assert history[0].revoked_at is not None


@pytest.mark.parametrize("collection", ["identity-bindings", "business-role-assignments"])
def test_http_machine_child_must_exist_and_belong_to_exact_path_parent(
    machine_http: MachineHttp, secured: SecuredHttp, collection: str
) -> None:
    child_id = (
        machine_http.binding_id if collection == "identity-bindings" else machine_http.assignment_id
    )
    bindings = machine_http.repository.list_bindings(machine_http.service_id)
    assignments = machine_http.repository.list_assignments(machine_http.service_id)
    headers = bearer("admin-token")
    for parent_id, target_id in (
        (machine_http.other_id, child_id),
        (machine_http.service_id, uuid4()),
        (uuid4(), child_id),
        (secured.admin_id, child_id),
    ):
        path = f"/v1/service-identities/{parent_id}/{collection}/{target_id}"
        assert access_request(machine_http.app, "DELETE", path, headers=headers)[0] == 403
    assert machine_http.repository.list_bindings(machine_http.service_id) == bindings
    assert machine_http.repository.list_assignments(machine_http.service_id) == assignments


@pytest.mark.parametrize("collection", ["identity-bindings", "business-role-assignments"])
@pytest.mark.parametrize("method", ["GET", "POST", "DELETE"])
def test_machine_http_has_no_unauthenticated_or_ordinary_user_administration(
    machine_http: MachineHttp, collection: str, method: str
) -> None:
    path = f"/v1/service-identities/{machine_http.service_id}/{collection}"
    payload = (
        {"issuer": "https://http.example.test", "subject": "new-worker"}
        if collection == "identity-bindings"
        else {"role_id": str(machine_http.business_role_id)}
    )
    if method == "DELETE":
        child_id = (
            machine_http.binding_id
            if collection == "identity-bindings"
            else machine_http.assignment_id
        )
        path += f"/{child_id}"
    assert (
        access_request(machine_http.app, method, path, payload if method == "POST" else None)[0]
        == 401
    )
    assert (
        access_request(
            machine_http.app,
            method,
            path,
            payload if method == "POST" else None,
            bearer("reader-token"),
        )[0]
        == 403
    )
    assert len(machine_http.repository.list_bindings(machine_http.service_id)) == 1
    assert len(machine_http.repository.list_assignments(machine_http.service_id)) == 1


def test_machine_http_rejects_caller_authority_fields_without_writes(
    machine_http: MachineHttp,
) -> None:
    headers = bearer("admin-token")
    for collection, valid in (
        ("identity-bindings", {"issuer": "https://http.example.test", "subject": "never-bound"}),
        ("business-role-assignments", {"role_id": str(machine_http.business_role_id)}),
    ):
        for field in ("actor_id", "platform_user_id", "roles", "owner", "environment"):
            assert (
                access_request(
                    machine_http.app,
                    "POST",
                    f"/v1/service-identities/{machine_http.other_id}/{collection}",
                    {**valid, field: "untrusted"},
                    headers,
                )[0]
                == 422
            )
    assert machine_http.repository.list_bindings(machine_http.other_id) == ()
    assert machine_http.repository.list_assignments(machine_http.other_id) == ()


def test_machine_collection_read_scope_is_bound_to_real_service_parent(
    machine_http: MachineHttp, secured: SecuredHttp
) -> None:
    role = secured.roles.create_role(code="machine-reader", name="Scoped machine reader")
    secured.roles.assign_user(role.id, secured.reader_id)
    policies = tuple(
        PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            "read",
            resource_type,
            DecisionEffect.ALLOW,
            DataScope.EXPLICIT_RESOURCES,
            resource_ids=(machine_http.service_id,),
        )
        for resource_type in ("service_identity_binding", "service_role_assignment")
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM, role.id, policies, expected_version=1, actor_id=secured.admin_id
    )
    for collection in ("identity-bindings", "business-role-assignments"):
        for service_id, expected in (
            (machine_http.service_id, 200),
            (machine_http.other_id, 403),
            (uuid4(), 403),
        ):
            assert (
                access_request(
                    machine_http.app,
                    "GET",
                    f"/v1/service-identities/{service_id}/{collection}",
                    headers=bearer("reader-token"),
                )[0]
                == expected
            )


def test_disabled_machine_blocks_new_binding_and_assignment_without_erasing_history(
    machine_http: MachineHttp, secured: SecuredHttp
) -> None:
    before_bindings = machine_http.repository.list_bindings(machine_http.service_id)
    before_assignments = machine_http.repository.list_assignments(machine_http.service_id)
    secured.identities.set_service_identity_status(
        machine_http.service_id, LifecycleStatus.DISABLED
    )
    for collection, payload in (
        ("identity-bindings", {"issuer": "https://http.example.test", "subject": "disabled"}),
        ("business-role-assignments", {"role_id": str(machine_http.business_role_id)}),
    ):
        assert (
            access_request(
                machine_http.app,
                "POST",
                f"/v1/service-identities/{machine_http.service_id}/{collection}",
                payload,
                bearer("admin-token"),
            )[0]
            == 409
        )
    assert machine_http.repository.list_bindings(machine_http.service_id) == before_bindings
    assert machine_http.repository.list_assignments(machine_http.service_id) == before_assignments
