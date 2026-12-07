"""Subject policy rows are validated with the snapshot's own policy contract before any write."""

from __future__ import annotations

from types import SimpleNamespace
from uuid import uuid4

import pytest

from agent_platform_api.authorization.errors import InvalidPolicyRowError
from agent_platform_api.authorization.service import validate_subject_rows

BUSINESS = uuid4()


def row(**extra):  # type: ignore[no-untyped-def]
    return {
        "subject": {"kind": "person", "user_ids": [str(uuid4())]},
        "action": "read",
        "resource_type": "business_resource",
        "effect": "allow",
        "data_scope": "instance_participant",
        "field_scope": "own_nodes",
        "resource_ids": [],
        "environment": "TEST",
        "business_version_id": uuid4(),
        **extra,
    }


def test_a_row_pinned_to_a_version_is_valid() -> None:
    validate_subject_rows(BUSINESS, (row(), row(data_scope="all", field_scope="all_nodes")))


@pytest.mark.parametrize(
    "bad",
    [
        {"business_version_id": None},
        {"action": "no_such_action"},
        {"resource_type": "no_such_type"},
        {"environment": " "},
        {"data_scope": "explicit_resources"},
        {"resource_ids": [str(uuid4())]},
        {"effect": "maybe"},
        {"data_scope": "invalid_scope"},
    ],
)
def test_rows_the_snapshot_would_reject_never_reach_a_write(bad: dict[str, object]) -> None:
    with pytest.raises(InvalidPolicyRowError):
        validate_subject_rows(BUSINESS, (row(), row(**bad)))


def test_http_maps_the_error_to_422_invalid_policy_row() -> None:
    import inspect

    from agent_platform_api.authorization import http

    source = inspect.getsource(http)
    assert "InvalidPolicyRowError" in source and '422, "invalid_policy_row"' in source


def test_data_access_routes_are_application_authorized_and_duplicates_map_to_422() -> None:
    import inspect

    from agent_platform_api.authorization import http

    business = str(uuid4())
    for method in ("GET", "PUT"):
        route = http._route(method, f"/v1/businesses/{business}/data-access", b"{}")
        assert route.operation is None
    assert '422, "data_access_duplicate_subject"' in inspect.getsource(http)


def test_rules_for_a_business_without_frozen_versions_are_refused_not_dropped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from fastapi import HTTPException

    from agent_platform_api.business import data_access_api

    saved: list[object] = []
    access = SimpleNamespace(
        replace_data_access=lambda b, rules, expected, versions: (
            saved.append((rules, versions)) or ((), 1)
        )
    )
    monkeypatch.setattr(data_access_api, "_versions", lambda request, business_id: ())
    monkeypatch.setattr(data_access_api, "_response", lambda *a: a)
    rule = {
        "subject": {"kind": "person", "user_ids": [str(uuid4())]},
        "scope": "all",
        "fields": "all_nodes",
    }
    body = data_access_api.DataAccessReplacement.model_validate(
        {"expected_version": 1, "rules": [rule]}
    )
    with pytest.raises(HTTPException) as caught:
        data_access_api.replace_data_access(uuid4(), body, None, access)  # type: ignore[arg-type]
    assert caught.value.status_code == 409 and caught.value.detail == {
        "code": "data_access_requires_frozen_version"
    }
    assert saved == []
    empty = data_access_api.DataAccessReplacement.model_validate(
        {"expected_version": 1, "rules": []}
    )
    data_access_api.replace_data_access(uuid4(), empty, None, access)  # type: ignore[arg-type]
    assert saved == [((), ())]
