"""Version-free data-access rules over version-pinned subject policy rows (stage C1)."""

from __future__ import annotations

from uuid import uuid4

import pytest

from agent_platform_api.authorization.data_access import (
    collapse,
    expand,
    is_data_access_row,
    writable,
)
from agent_platform_api.authorization.errors import DataAccessDuplicateSubjectError
from agent_platform_api.authorization.service import validate_subject_rows

BUSINESS = uuid4()
V1, V2 = uuid4(), uuid4()


def person(user=None):  # type: ignore[no-untyped-def]
    return {"kind": "person", "user_ids": [str(user or uuid4())]}


def test_a_rule_expands_to_one_valid_row_per_frozen_version() -> None:
    rule = {"subject": person(), "scope": "participants", "fields": "own_nodes"}
    rows = expand((rule,), (V1, V2))
    assert [row["business_version_id"] for row in rows] == [V1, V2]
    assert {row["data_scope"] for row in rows} == {"instance_participant"}
    assert all(
        row["action"] == "read" and row["resource_type"] == "business_resource" for row in rows
    )
    validate_subject_rows(BUSINESS, rows)
    assert expand(({**rule, "scope": "all"},), (V1,))[0]["data_scope"] == "all"


def test_rows_collapse_back_to_one_rule_across_versions() -> None:
    subject = person()
    rows = expand(({"subject": subject, "scope": "all", "fields": "all_nodes"},), (V1, V2))
    assert collapse(rows) == [{"subject": subject, "scope": "all", "fields": "all_nodes"}]


def test_two_rules_for_the_same_subject_are_rejected() -> None:
    subject = person()
    rules = (
        {"subject": subject, "scope": "all", "fields": "all_nodes"},
        {"subject": subject, "scope": "participants", "fields": "own_nodes"},
    )
    with pytest.raises(DataAccessDuplicateSubjectError):
        expand(rules, (V1,))


def test_only_participant_or_all_read_allow_rows_belong_to_the_editor() -> None:
    rule = expand(({"subject": person(), "scope": "all", "fields": "own_nodes"},), (V1,))[0]
    assert is_data_access_row(rule)
    for change in (
        {"effect": "deny"},
        {"data_scope": "organization"},
        {"field_scope": None},
        {"action": "execute"},
        {"resource_ids": [str(uuid4())]},
    ):
        assert not is_data_access_row({**rule, **change})
    assert writable({**rule, "id": uuid4(), "valid_from_version": 3})["business_version_id"] == V1
    assert "id" not in writable({**rule, "id": uuid4()})
