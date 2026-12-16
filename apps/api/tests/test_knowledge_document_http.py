# ruff: noqa: E501
"""The document deletion / stop routes through the real app and authorization middleware."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import database as database
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_knowledge_autopilot import ACTOR, Latest, services

from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.document_deletion import DocumentDeletionService

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

ASSET, FILE = uuid4(), uuid4()


class Deletions(DocumentDeletionService):
    def __init__(self) -> None:
        self.allowed: set[UUID] = set()
        self.calls: list[tuple[str, UUID, UUID | None]] = []

    def _check(self, actor: Any) -> None:
        if actor.id not in self.allowed:
            raise AccessDeniedError()

    def delete(self, asset_id: UUID, file_id: UUID, actor: Any, trace: UUID) -> dict[str, Any]:
        self._check(actor)
        self.calls.append(("delete", asset_id, file_id))
        return {
            "file_id": str(file_id),
            "label": "合同.pdf",
            "engine_state": "deleted",
            "engine_code": None,
            "attempts": 1,
        }

    def retry(self, asset_id: UUID, file_id: UUID, actor: Any, trace: UUID) -> dict[str, Any]:
        self._check(actor)
        self.calls.append(("retry", asset_id, file_id))
        return {
            "file_id": str(file_id),
            "label": "合同.pdf",
            "engine_state": "deleted",
            "engine_code": None,
            "attempts": 2,
        }

    def states(self, asset_id: UUID, actor: Any, trace: UUID) -> list[dict[str, Any]]:
        self._check(actor)
        self.calls.append(("states", asset_id, None))
        return []


def routes() -> list[tuple[str, str]]:
    base = f"/v1/knowledge-assets/{ASSET}"
    return [
        ("GET", base + "/document-deletions"),
        ("POST", base + f"/documents/{FILE}/deletion"),
        ("POST", base + f"/documents/{FILE}/deletion/retry"),
    ]


def test_deletion_routes_reach_their_handler_for_an_authorized_non_admin_and_deny_others(
    secured: SecuredHttp,
) -> None:
    service = Deletions()
    secured.app.state.knowledge_document_deletion = service
    reader = bearer("reader-token")
    for method, path in routes():
        assert access_request(secured.app, method, path, {} if method == "POST" else None)[0] == 401
        assert (
            access_request(secured.app, method, path, {} if method == "POST" else None, reader)[0]
            == 403
        )
    assert service.calls == []
    service.allowed.add(secured.reader_id)
    statuses = [
        access_request(secured.app, method, path, {} if method == "POST" else None, reader)[0]
        for method, path in routes()
    ]
    assert statuses == [200, 202, 200]
    assert [call[0] for call in service.calls] == ["states", "delete", "retry"]


def test_stopping_a_processing_run_reaches_the_handler_through_the_middleware(
    secured: SecuredHttp,
) -> None:
    configurations, execution, publications, _ = services()
    pilot = Latest(configurations, execution, publications)
    secured.app.state.knowledge_autopilot = pilot
    path = f"/v1/knowledge-assets/{ASSET}/auto-process/stop"
    reader = bearer("reader-token")
    assert access_request(secured.app, "POST", path, {})[0] == 401
    pilot.request(ASSET, ACTOR)
    status, body = access_request(secured.app, "POST", path, {}, reader)
    assert status == 200 and isinstance(body, dict)
    assert body["state"] == "failed" and body["error_code"] == "stopped_by_user"

    def denied(*_args: object) -> object:
        raise AccessDeniedError()

    pilot.configurations.options = denied  # type: ignore[union-attr]
    assert access_request(secured.app, "POST", path, {}, reader)[0] == 403
