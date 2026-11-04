import json
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from test_knowledge_execution_service import Fixture
from test_model_credential_ingress import request

from agent_platform_api.authorization.http import _knowledge_execution_route, _route
from agent_platform_api.content.api import get_subject
from agent_platform_api.content.execution_api import get_execution, router
from agent_platform_api.content.execution_domain import ExecutionError
from agent_platform_api.content.execution_service import NormalKnowledgeService


def fixture():
    f = Fixture()
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_execution] = lambda: f.service
    app.dependency_overrides[get_subject] = lambda: f.actor
    return f, app, f"/v1/knowledge-assets/{f.command.asset_id}/execution"


def test_real_service_http_confirm_submit_and_recover_without_second_launch():
    f, app, base = fixture()
    status, offered, headers, _ = request(
        app,
        path=base + "/offer",
        method="GET",
        query=f"generation_id={f.generation.id}&kind=process".encode(),
    )
    assert status == 200 and headers[b"cache-control"] == b"no-store"
    key = str(uuid4())
    body = {
        "generation_id": str(f.generation.id),
        "kind": "process",
        "offer_digest": offered["digest"],
        "limit": f.budget.limit.model_dump(mode="json"),
        "expires_at": f.budget.expires_at.isoformat(),
        "idempotency_key": key,
    }
    status, budget, _, _ = request(app, path=base + "/budgets", chunks=(json.dumps(body).encode(),))
    assert status == 201
    assert request(app, path=base + "/budget-receipts/" + key, method="GET")[1] == budget
    body = {
        "generation_id": str(f.generation.id),
        "budget_id": budget["id"],
        "kind": "process",
        "idempotency_key": str(uuid4()),
    }
    status, command, _, _ = request(
        app, path=base + "/commands", chunks=(json.dumps(body).encode(),)
    )
    assert status == 202 and command["state"]["status"] == "queued"
    assert (
        request(app, path=base + "/receipts/" + body["idempotency_key"], method="GET")[1] == command
    )
    assert (
        request(app, path=base + "/commands/" + command["command"]["id"], method="GET")[1]
        == command
    )
    assert f.launch.call_count == 1


@pytest.mark.parametrize(
    "query",
    [
        b"kind=process&kind=retrieve",
        b"kind=bad",
        b"kind=process&endpoint=private",
        b"kind=process&generation_id=bad",
    ],
)
def test_offer_rejects_invalid_or_duplicate_parameters_without_service_call(query):
    f, app, base = fixture()
    service = Mock(spec=NormalKnowledgeService)
    app.dependency_overrides[get_execution] = lambda: service
    status, body, headers, _ = request(app, path=base + "/offer", method="GET", query=query)
    assert status == 422 and "private" not in str(body)
    assert headers[b"cache-control"] == b"no-store"
    service.offer.assert_not_called()


def test_bad_command_cannot_inject_endpoint_actor_or_credential():
    f, app, base = fixture()
    service = Mock(spec=NormalKnowledgeService)
    app.dependency_overrides[get_execution] = lambda: service
    status, body, _, _ = request(
        app,
        path=base + "/commands",
        chunks=(
            json.dumps(
                {
                    "kind": "process",
                    "actor_id": str(uuid4()),
                    "endpoint": "private",
                    "credential": "private",
                }
            ).encode(),
        ),
    )
    assert status == 422 and body == {"code": "invalid_knowledge_execution_input"}
    service.start.assert_not_called()


def test_missing_original_receipt_is_404_with_no_resend():
    f, app, base = fixture()
    status, body, headers, _ = request(app, path=base + "/receipts/" + str(uuid4()), method="GET")
    assert status == 404 and body["code"] == "knowledge_command_not_found"
    assert headers[b"cache-control"] == b"no-store"
    f.launch.assert_not_called()


@pytest.mark.parametrize(
    "method,suffix",
    [
        ("GET", "/offer"),
        ("GET", "/budgets"),
        ("POST", "/budgets"),
        ("GET", "/budget-receipts/id"),
        ("POST", "/commands"),
        ("GET", "/commands/id"),
        ("POST", "/commands/id/resume"),
        ("GET", "/receipts/id"),
        ("GET", "/reports/id"),
        ("POST", "/publications"),
        ("GET", "/publication-receipts/id"),
        ("GET", "/publications"),
    ],
)
def test_access_boundary_delegates_only_documented_normal_routes(method, suffix):
    path = "/v1/knowledge-assets/id/execution" + suffix
    assert _knowledge_execution_route(method, path)
    assert _route(method, path, b"{}").operation is None
    assert not _knowledge_execution_route("DELETE", path)
    assert not _knowledge_execution_route(method, path + "/extra")


def test_execution_error_remains_actionable_conflict_without_raw_exception():
    f, app, base = fixture()
    f.service.offer = Mock(side_effect=ExecutionError("knowledge_budget_owner_required"))
    status, body, _, _ = request(
        app,
        path=base + "/offer",
        method="GET",
        query=f"generation_id={f.generation.id}&kind=process".encode(),
    )
    assert status == 409 and body == {"code": "knowledge_budget_owner_required"}
