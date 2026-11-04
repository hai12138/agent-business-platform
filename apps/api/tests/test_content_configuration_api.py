"""Source-selection protocol and authority checks; no engine, network or model expense."""

import json
from contextlib import nullcontext
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from test_content_configuration import configuration_fixture
from test_model_credential_ingress import request

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.api import content_error, get_subject
from agent_platform_api.content.configuration import ConfiguredGeneration, LocalKnowledgeCatalog
from agent_platform_api.content.configuration_api import get_configurations, router
from agent_platform_api.content.configuration_service import ConfiguredGenerationService
from agent_platform_api.content.domain import ContentError, SourceRecord, digest
from agent_platform_api.content.live_commands import LiveCommandService


def fixture() -> tuple[FastAPI, Any, ConfiguredGeneration, Subject]:
    actor = Subject(uuid4(), SubjectKind.HUMAN)
    configuration = configuration_fixture()
    sources = (
        SourceRecord(
            id=uuid4(), file_id=uuid4(), sha256="a" * 64, label="original.txt", position=0
        ),
    )
    row = ConfiguredGeneration(
        id=uuid4(),
        asset_id=uuid4(),
        source_revision=2,
        sources=sources,
        source_digest=digest([s.model_dump(mode="json") for s in sources]),
        configuration=configuration,
        configuration_digest=configuration.reference().sha256,
        actor_id=actor.id,
        trace_id=uuid4(),
        idempotency_key=uuid4(),
        request_digest="b" * 64,
        event_id=uuid4(),
        created_at=datetime.now(UTC),
    )
    service = Mock(spec=ConfiguredGenerationService)
    service.options.return_value = (2, (configuration,))
    service.page.return_value = ((row,), None)
    service.capture.return_value = row
    service.receipt.return_value = row
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_configurations] = lambda: service
    app.dependency_overrides[get_subject] = lambda: actor
    app.add_exception_handler(ContentError, content_error)
    return app, service, row, actor


def test_options_history_capture_and_original_receipt_are_distinct_routes() -> None:
    app, service, row, actor = fixture()
    base = "/v1/knowledge-assets/" + str(row.asset_id) + "/source-processing"
    status, body, headers, _ = request(app, path=base + "/options", method="GET")
    assert status == 200 and body["source_revision"] == 2
    assert headers[b"cache-control"] == b"no-store"
    assert body["configurations"] == [
        {
            "reference": row.configuration.reference().model_dump(mode="json"),
            "configuration": row.configuration.model_dump(mode="json"),
        }
    ]
    status, body, _, _ = request(app, path=base + "/generations", method="GET", query=b"revision=2")
    assert status == 200 and body["items"] == [row.model_dump(mode="json")]
    payload = {
        "expected_revision": 2,
        "configuration": row.configuration.reference().model_dump(mode="json"),
        "idempotency_key": str(row.idempotency_key),
    }
    status, body, _, _ = request(
        app, path=base + "/generations", chunks=(json.dumps(payload).encode(),)
    )
    assert status == 201 and body == row.model_dump(mode="json")
    status, recovered, _, _ = request(
        app, path=base + "/receipts/" + str(row.idempotency_key), method="GET"
    )
    assert status == 200 and recovered == body
    service.capture.assert_called_once()
    assert service.capture.call_args.args[0] == row.asset_id
    assert service.capture.call_args.args[2] == actor
    service.receipt.assert_called_once()


@pytest.mark.parametrize(
    "query",
    [
        b"revision=2&revision=3",
        b"revision=0",
        b"revision=2&limit=51",
        b"revision=2&offset=-1",
        b"endpoint=untrusted",
    ],
)
def test_generation_list_rejects_invalid_or_duplicate_query(query: bytes) -> None:
    app, service, row, _ = fixture()
    status, body, _, _ = request(
        app,
        path=f"/v1/knowledge-assets/{row.asset_id}/source-processing/generations",
        method="GET",
        query=query,
    )
    assert status == 422 and "untrusted" not in str(body)
    service.page.assert_not_called()


@pytest.mark.parametrize(
    "field,value",
    [("expected_revision", True), ("endpoint", "untrusted"), ("credential", "private-value")],
)
def test_capture_rejects_forged_configuration_fields_without_reflecting_input(
    field: str, value: object
) -> None:
    app, service, row, _ = fixture()
    payload = {
        "expected_revision": 2,
        "configuration": row.configuration.reference().model_dump(mode="json"),
        "idempotency_key": str(row.idempotency_key),
        field: value,
    }
    status, body, _, _ = request(
        app,
        path=f"/v1/knowledge-assets/{row.asset_id}/source-processing/generations",
        chunks=(json.dumps(payload).encode(),),
    )
    assert status == 422 and body == {"code": "invalid_content_input"}
    service.capture.assert_not_called()


def test_options_require_current_ingest_and_source_read_without_minting_configuration() -> None:
    _, _, row, actor = fixture()
    content = Mock()
    content.repository.transaction.side_effect = nullcontext
    current = SimpleNamespace(id=row.asset_id, environment="TEST", revision=2, disabled=False)
    content.asset.return_value = current
    service: Any = object.__new__(ConfiguredGenerationService)
    service.content = content
    service.catalog = LocalKnowledgeCatalog((row.configuration,))
    trace = uuid4()
    assert service.options(row.asset_id, actor, trace) == (2, (row.configuration,))
    content.require.assert_called_once_with(
        actor, "knowledge_asset", "ingest", row.asset_id, "TEST", trace
    )
    content.source_access.assert_called_once_with(current, actor, trace)
    content.source_access.side_effect = AccessDeniedError()
    with pytest.raises(AccessDeniedError):
        service.options(row.asset_id, actor, trace)
    content.require.side_effect = AccessDeniedError()
    with pytest.raises(AccessDeniedError):
        service.options(row.asset_id, actor, trace)


def selection_service(row: ConfiguredGeneration) -> Any:
    service: Any = object.__new__(LiveCommandService)
    service.content = SimpleNamespace(repository=SimpleNamespace(transaction=nullcontext))
    service._asset = Mock(return_value=SimpleNamespace(revision=2))
    service.repository = SimpleNamespace(
        current_publication=Mock(return_value=None),
        generation_ids=Mock(return_value=(row.id, uuid4())),
        state=Mock(side_effect=ContentError("live_completion_unavailable")),
        target=Mock(),
    )
    service.live = SimpleNamespace(
        configurations=SimpleNamespace(
            repository=SimpleNamespace(generation=Mock(return_value=row)),
            catalog=LocalKnowledgeCatalog((row.configuration,)),
        )
    )
    service._retrieval_scope = Mock(side_effect=AccessDeniedError())
    service._publication_scope = Mock(side_effect=AccessDeniedError())
    return service


def test_exact_generation_selection_does_not_infer_the_first_or_latest_and_keeps_denials() -> None:
    _, _, row, actor = fixture()
    service = selection_service(row)
    assert service.capabilities(row.asset_id, actor, uuid4()).generation_id is None
    service.repository.generation_ids.reset_mock()
    selected = service.capabilities(row.asset_id, actor, uuid4(), generation_id=row.id)
    assert selected.generation_id == row.id
    assert not selected.retrieve_allowed and not selected.publish_allowed
    assert "live_permission_denied" in selected.blockers
    service.repository.generation_ids.assert_not_called()


@pytest.mark.parametrize("change", ["asset", "revision", "configuration"])
def test_explicit_generation_never_uses_foreign_stale_or_uninstalled_configuration(
    change: str,
) -> None:
    _, _, row, actor = fixture()
    service = selection_service(row)
    bad = row.model_copy(
        update={"asset_id": uuid4()}
        if change == "asset"
        else {"source_revision": 1}
        if change == "revision"
        else {"configuration": configuration_fixture()}
    )
    service.live.configurations.repository.generation.return_value = bad
    with pytest.raises(ContentError, match="configured_generation_not_found"):
        service.capabilities(row.asset_id, actor, uuid4(), generation_id=row.id)


def test_authentication_dispatch_admits_only_the_four_source_selection_routes() -> None:
    from agent_platform_api.authorization.http import _content_configuration_route, _route

    root = f"/v1/knowledge-assets/{uuid4()}/source-processing"
    routes = [
        ("GET", "/options"),
        ("GET", "/generations"),
        ("POST", "/generations"),
        ("GET", f"/receipts/{uuid4()}"),
    ]
    for method, suffix in routes:
        assert _content_configuration_route(method, root + suffix)
        assert _route(method, root + suffix, b"{}").operation is None
        assert not _content_configuration_route("DELETE", root + suffix)
        assert not _content_configuration_route(method, root + suffix + "/extra")
    assert not _content_configuration_route("POST", root + "/options")
    assert not _content_configuration_route("POST", root + f"/receipts/{uuid4()}")
