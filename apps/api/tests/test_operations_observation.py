import base64
import json
from datetime import UTC, datetime, timedelta
from typing import cast
from unittest.mock import Mock
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.catalog import ADMIN_ACTIONS, is_known_action
from agent_platform_api.authorization.domain import PermissionDomain
from agent_platform_api.authorization.http import _route
from agent_platform_api.operations.api import csv_page, export, observations, summary
from agent_platform_api.operations.models import (
    ExportQuery,
    Observation,
    ObservationPage,
    ObservationQuery,
    decode_cursor,
    encode_cursor,
)
from agent_platform_api.operations.repository import OperationsRepository, predicate

NOW = datetime(2026, 11, 4, tzinfo=UTC)


def record(**changes: object) -> Observation:
    return Observation.model_validate(
        {
            "id": str(uuid4()),
            "source": "command",
            "occurred_at": NOW,
            "action": "task",
            "resource_type": "human_task",
            "outcome": "failed",
            **changes,
        }
    )


def test_cursor_preserves_tied_event_order_and_aware_time() -> None:
    row = record()
    assert decode_cursor(encode_cursor(row)) == (NOW, "command", row.id)
    assert ObservationQuery(cursor=encode_cursor(row), as_of=NOW).cursor


@pytest.mark.parametrize(
    "value",
    [
        "x",
        "====",
        base64.b64encode(b"{}").decode(),
        base64.b64encode(json.dumps(["2026-01-01", "command", str(uuid4())]).encode()).decode(),
        base64.b64encode(json.dumps([NOW.isoformat(), "invented", str(uuid4())]).encode()).decode(),
        base64.b64encode(json.dumps([NOW.isoformat(), "command", "bad-id"]).encode()).decode(),
    ],
)
def test_invalid_cursor_rejected(value: str) -> None:
    with pytest.raises(ValidationError):
        ObservationQuery(cursor=value, as_of=NOW)


def test_query_bounds_and_time_order() -> None:
    for values in (
        {"limit": 201},
        {"limit": 0},
        {"query": "x" * 161},
        {"from_time": NOW + timedelta(seconds=1), "as_of": NOW},
        {"cursor": encode_cursor(record())},
        {"as_of": "2026-11-04"},
    ):
        with pytest.raises(ValidationError):
            ObservationQuery.model_validate(values)


def test_search_is_bound_literal_not_sql_or_wildcards() -> None:
    value = "%' OR 1=1 --"
    query = ObservationQuery(query=value, business_id=UUID(int=3), source="command")
    clause, params = predicate(query, NOW)
    assert value not in clause.as_string()
    assert "strpos" in clause.as_string()
    assert params == [NOW, "command", UUID(int=3), value.lower()]


def test_csv_has_metadata_only_and_quotes_spreadsheet_formulas() -> None:
    page = ObservationPage(
        items=(record(action="=formula", error_code="network_failure"),),
        total=1,
        as_of=NOW,
        digest="a" * 64,
    )
    value = csv_page(page)
    assert value.startswith("\ufeffid,source,occurred_at")
    assert "'=formula" in value and "network_failure" in value
    assert all(field not in value for field in ("payload", "fields", "prompt", "credential"))


def test_exports_require_both_authorities_and_same_displayed_page() -> None:
    access = Mock(spec=AccessApplication)
    repo = Mock(spec=OperationsRepository)
    page = ObservationPage(items=(record(),), total=1, as_of=NOW, digest="a" * 64)
    repo.observations.return_value = page
    request = ExportQuery(query=ObservationQuery(as_of=NOW), expected_digest="a" * 64)
    response = export("audit", request, access, repo)
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    assert access.require.call_args_list[0].args == (Operation("read", "audit_event"),)
    assert access.require.call_args_list[1].args == (Operation("export", "audit_event"),)
    with pytest.raises(HTTPException) as changed:
        export("audit", request.model_copy(update={"expected_digest": "b" * 64}), access, repo)
    assert changed.value.status_code == 409
    with pytest.raises(HTTPException) as missing:
        export("audit", request.model_copy(update={"query": ObservationQuery()}), access, repo)
    assert missing.value.status_code == 422


@pytest.mark.parametrize("kind", ["audit", "runtime"])
def test_denial_prevents_repository_reads(kind: str) -> None:
    access = Mock(spec=AccessApplication)
    access.require.side_effect = HTTPException(403, "denied")
    repo = Mock(spec=OperationsRepository)
    with pytest.raises(HTTPException):
        observations(cast("object", kind), ObservationQuery(), access, repo)  # type: ignore[arg-type]
    repo.observations.assert_not_called()
    with pytest.raises(HTTPException):
        summary(access, repo)
    repo.summary.assert_not_called()


def test_finite_routes_and_independent_catalog_do_not_change_bootstrap() -> None:
    for resource in ("audit_event", "runtime_observation"):
        for action in ("read", "export"):
            assert is_known_action(PermissionDomain.PLATFORM, resource, action)
            assert not any(item.resource_type == resource for item in ADMIN_ACTIONS)
    assert _route("GET", "/v1/operations/audit", b"").operation is None
    assert _route("POST", "/v1/operations/runtime/export", b"{}").operation is None
    assert _route("DELETE", "/v1/operations/audit", b"").operation is not None
