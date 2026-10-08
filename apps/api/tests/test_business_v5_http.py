from uuid import UUID, uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_v5_contract import bindings, legacy

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.service import ModelingService
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def grant(secured: SecuredHttp, role_id: UUID, actions: tuple[str, ...]) -> None:
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role_id,
        tuple(
            PermissionPolicy(
                uuid4(),
                role_id,
                PermissionDomain.PLATFORM,
                action,
                "business_definition",
                DecisionEffect.ALLOW,
            )
            for action in actions
        ),
        expected_version=secured.store.policy_state()[0],
        actor_id=secured.admin_id,
    )


def author(secured: SecuredHttp, dsn: str) -> tuple[ModelingService, UUID]:
    service = ModelingService(PostgresBusinessRepository(dsn))
    secured.app.state.modeling_service = service
    role = secured.roles.create_role(code="v5-author", name="Explicit v5 author")
    secured.roles.assign_user(role.id, secured.reader_id)
    grant(secured, role.id, ("create", "read", "update", "propose", "confirm", "freeze"))
    return service, role.id


def test_v5_http_confirmation_persists_exact_edges_and_preserves_old_frozen_version(
    secured: SecuredHttp,
    modeling_database: str,
) -> None:
    service, _ = author(secured, modeling_database)
    headers = bearer("reader-token")
    status, created = access_request(
        secured.app,
        "POST",
        "/v1/businesses",
        {"blueprint": legacy().model_dump(mode="json")},
        headers,
    )
    assert status == 201 and isinstance(created, dict), created
    business_id = UUID(created["id"])
    base = "/v1/businesses/" + created["id"]
    status, frozen = access_request(
        secured.app,
        "POST",
        base + "/versions",
        {"expected_revision": 1},
        headers,
    )
    assert status == 201 and isinstance(frozen, dict), frozen
    old_version = service.version(business_id, UUID(frozen["id"]))
    old_payload = old_version.model_dump_json()
    config = bindings()
    manifest_id = UUID(config["bindings"][0]["manifest"]["resource_id"])
    status, pending = access_request(
        secured.app,
        "POST",
        base + "/proposals",
        {
            "expected_revision": 1,
            "interview": {
                "statement": "Confirm plugin metadata only",
                "operations": [{"kind": "set_plugin_runtime", "value": config}],
            },
        },
        headers,
    )
    assert status == 201 and isinstance(pending, dict), pending
    assert pending["proposed"]["schema_version"] == "5"
    assert service.get(business_id).blueprint.schema_version == "4"
    assert service.get(business_id).revision == 1
    assert service.impact(ResourceKind.PLUGIN, manifest_id) == ()
    confirm_path = base + "/proposals/" + pending["id"] + "/confirm"
    assert (
        access_request(
            secured.app,
            "POST",
            confirm_path,
            {"expected_revision": 2},
            headers,
        )[0]
        == 409
    )
    assert service.get_proposal(business_id, UUID(pending["id"])).status == "pending"
    status, accepted = access_request(
        secured.app,
        "POST",
        confirm_path,
        {"expected_revision": 1},
        headers,
    )
    assert status == 200 and isinstance(accepted, dict), accepted
    assert accepted["revision"] == 2 and accepted["draft_id"] == created["draft_id"]
    assert accepted["blueprint"]["plugin_runtime"]["bindings"][0]["manifest"]["version"] == "2"
    assert (
        access_request(
            secured.app,
            "POST",
            confirm_path,
            {"expected_revision": 1},
            headers,
        )[0]
        == 422
    )
    reloaded = ModelingService(PostgresBusinessRepository(modeling_database))
    assert reloaded.get(business_id).model_dump(mode="json") == accepted
    assert [r.number for r in reloaded.history(business_id)] == [1, 2]
    assert [e.operation for e in reloaded.events(business_id)] == [
        "business.created",
        "version.frozen",
        "proposal.confirmed",
    ]
    assert reloaded.version(business_id, old_version.id).model_dump_json() == old_payload
    assert reloaded.version(business_id, old_version.id).integrity_hash == frozen["integrity_hash"]
    impact = reloaded.impact(ResourceKind.PLUGIN, manifest_id)
    assert len(impact) == 1 and impact[0].business_id == business_id and impact[0].revision == 2
    assert impact[0].version_ids == ()
    status, readiness = access_request(secured.app, "GET", base + "/readiness", headers=headers)
    assert status == 200 and isinstance(readiness, dict)
    assert not readiness["test_ready"]
    assert any(
        f["key"] == "plugin_runtime/qualification"
        and f["state"] == "MissingDependency"
        and f["mandatory"]
        for f in readiness["facts"]
    )
    assert (
        access_request(
            secured.app,
            "POST",
            base + "/versions",
            {"expected_revision": 2},
            headers,
        )[0]
        == 422
    )
    assert reloaded.versions(business_id) == (old_version,)


def test_v5_http_rejects_direct_write_cross_parent_and_current_revocation(
    secured: SecuredHttp,
    modeling_database: str,
) -> None:
    service, role_id = author(secured, modeling_database)
    headers = bearer("reader-token")
    original = legacy()
    config = bindings()
    candidate = {
        **original.model_dump(mode="json"),
        "schema_version": "5",
        "plugin_runtime": config,
    }
    assert (
        access_request(secured.app, "POST", "/v1/businesses", {"blueprint": candidate}, headers)[0]
        == 422
    )
    first = service.create(original, actor_id=secured.reader_id, trace_id=uuid4())
    second = service.create(original, actor_id=secured.reader_id, trace_id=uuid4())
    base = "/v1/businesses/" + str(first.id)
    assert (
        access_request(
            secured.app,
            "PUT",
            base + "/draft",
            {"expected_revision": 1, "blueprint": candidate},
            headers,
        )[0]
        == 422
    )
    assert service.get(first.id) == first and len(service.history(first.id)) == 1
    command = {
        "expected_revision": 1,
        "interview": {
            "statement": "Explicit proposal",
            "operations": [{"kind": "set_plugin_runtime", "value": config}],
        },
    }
    assert (
        access_request(secured.app, "POST", base + "/proposals", command, bearer("admin-token"))[0]
        == 403
    )
    status, pending = access_request(secured.app, "POST", base + "/proposals", command, headers)
    assert status == 201 and isinstance(pending, dict), pending
    assert (
        access_request(
            secured.app,
            "POST",
            "/v1/businesses/" + str(second.id) + "/proposals/" + pending["id"] + "/confirm",
            {"expected_revision": 1},
            headers,
        )[0]
        == 404
    )
    grant(secured, role_id, ("create", "read", "update", "propose", "freeze"))
    assert (
        access_request(
            secured.app,
            "POST",
            base + "/proposals/" + pending["id"] + "/confirm",
            {"expected_revision": 1},
            headers,
        )[0]
        == 403
    )
    assert service.get(first.id) == first
    assert service.get_proposal(first.id, UUID(pending["id"])).status == "pending"
    grant(secured, role_id, ("create", "read", "update", "propose", "confirm", "freeze"))
    assert (
        access_request(
            secured.app,
            "POST",
            base + "/proposals/" + pending["id"] + "/confirm",
            {"expected_revision": 1},
            headers,
        )[0]
        == 200
    )
    assert (
        access_request(
            secured.app,
            "PUT",
            base + "/draft",
            {
                "expected_revision": 2,
                "blueprint": {**candidate, "plugin_runtime": {"bindings": []}},
            },
            headers,
        )[0]
        == 422
    )
    assert (
        access_request(
            secured.app,
            "PUT",
            base + "/draft",
            {"expected_revision": 2, "blueprint": original.model_dump(mode="json")},
            headers,
        )[0]
        == 422
    )
    assert service.get(first.id).revision == 2 and len(service.history(first.id)) == 2
    assert service.get(second.id) == second
