# ruff: noqa: E501
"""Draft suggestions: time field, enum values, classification by name."""

from __future__ import annotations

from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.suggest import (
    classification_of,
    enum_values_of,
    suggest_fields,
    time_field_of,
)
from agent_platform_api.datasets.worker import catalog_fields


def column(name: str, kind: str, comment: str = "", **extra: object) -> dict[str, object]:
    return {"name": name, "type": kind, "comment": comment, **extra}


def test_classification_by_name_and_comment() -> None:
    assert {n: classification_of(n) for n in ("phone", "mobile_no", "tel", "email", "home_address", "bank_card", "id_card", "idcard", "passport_no", "amount", "region")} == {
        "phone": "Sensitive", "mobile_no": "Sensitive", "tel": "Sensitive", "email": "Sensitive", "home_address": "Sensitive", "bank_card": "Sensitive",
        "id_card": "Restricted", "idcard": "Restricted", "passport_no": "Restricted", "amount": None, "region": None,
    }  # fmt: skip
    assert (
        classification_of("c1", "手机号") == "Sensitive"
        and classification_of("c2", "身份证号") == "Restricted"
        and classification_of("c3", "联系电话") == "Sensitive"
    )
    assert (
        classification_of("c4", "证件号码") == "Restricted"
        and classification_of("c5", "邮箱") == "Sensitive"
        and classification_of("c6", "收货地址") == "Sensitive"
    )


def test_the_time_field_prefers_business_and_created_dates_over_updated() -> None:
    cols = [
        column("updated_at", "datetime"),
        column("created_at", "datetime"),
        column("order_date", "date"),
        column("amount", "decimal"),
    ]
    assert time_field_of(cols) == "order_date"
    assert (
        time_field_of([column("updated_at", "datetime"), column("created_at", "datetime")])
        == "created_at"
    )
    assert (
        time_field_of([column("updated_at", "datetime"), column("modified_time", "datetime")])
        is None
    )
    assert (
        time_field_of([column("下单日期", "date")]) == "下单日期"
        and time_field_of([column("ts", "datetime")]) is None
    )
    assert time_field_of([column("name", "text"), column("biz_date", "text")]) is None


def test_enum_values_from_database_enums_and_low_cardinality_text_only() -> None:
    assert enum_values_of(column("s", "text", enum_values=["a", "b"])) == ["a", "b"]
    assert enum_values_of(
        column("s", "text", stats={"distinct": 3.0, "common_values": ["x", "y", "z"]})
    ) == ["x", "y", "z"]
    assert (
        enum_values_of(column("s", "text", stats={"distinct": 30.0, "common_values": ["x"] * 20}))
        == []
    )
    assert (
        enum_values_of(column("s", "text", stats={"distinct": -0.5, "common_values": ["x"]})) == []
    )
    assert (
        enum_values_of(
            column("n", "integer", stats={"distinct": 3.0, "common_values": ["1", "2", "3"]})
        )
        == []
    )
    assert (
        enum_values_of(column("s", "text", stats={"distinct": 5.0, "common_values": ["x", "y"]}))
        == []
    )  # list incomplete


def test_suggestions_become_flagged_defaults_of_the_draft() -> None:
    structure = {
        "primary_key": ["id"],
        "columns": [
            column("id", "bigint"), column("order_date", "date", "下单日期"), column("updated_at", "timestamp with time zone"),
            column("status", "public.order_status", "订单状态", enum_values=["待付款", "已付款"]),
            column("level", "text", stats={"distinct": 3.0, "common_values": ["A", "B", "C"]}), column("phone", "text", "手机号"), column("id_card", "text"),
        ],
    }  # fmt: skip
    fields, patch = suggest_fields(structure, catalog_fields(structure))
    by = {f["source_name"]: f for f in fields}
    assert patch == {"primary_key": ["id"], "time_field": "order_date", "grain": "day"}
    assert by["status"]["type"] == "enum" and by["status"]["enum_values"] == ["待付款", "已付款"]
    assert by["level"]["type"] == "enum" and by["level"]["enum_values"] == ["A", "B", "C"]
    assert (by["phone"]["classification"], by["phone"]["classification_suggested"]) == (
        "Sensitive",
        True,
    )
    assert (by["id_card"]["classification"], by["id_card"]["classification_suggested"]) == (
        "Restricted",
        True,
    )
    assert "classification" not in by["order_date"]
    definition = DatasetDefinition.model_validate({**patch, "fields": fields})
    assert definition.time_field == "order_date" and {
        f.source_name for f in definition.fields if f.classification_suggested
    } == {"phone", "id_card"}
    assert "classification_suggested" not in DatasetDefinition.model_validate(
        {"fields": [by["order_date"]]}
    ).fields[0].model_dump(mode="json")


def test_analysis_waits_for_the_review_of_suggested_classifications() -> None:
    from types import SimpleNamespace
    from unittest.mock import Mock
    from uuid import uuid4

    import pytest

    from agent_platform_api.datasets.domain import DatasetError
    from agent_platform_api.datasets.service import DatasetApplication

    fields = [
        {
            "source_name": "phone",
            "label": "手机",
            "type": "text",
            "classification": "Sensitive",
            "classification_suggested": True,
        }
    ]
    repository = Mock()
    repository.latest_snapshot.return_value = object()
    repository.draft_definition.return_value = DatasetDefinition.model_validate({"fields": fields})
    app = DatasetApplication.__new__(DatasetApplication)
    app.repository = repository
    app._dataset = lambda dataset_id, action: SimpleNamespace(
        id=dataset_id, tenant_id=uuid4(), source_id=uuid4(), binding_id=uuid4(), binding_revision=1
    )  # type: ignore[method-assign]
    app._actor = lambda: uuid4()  # type: ignore[method-assign]
    with pytest.raises(DatasetError, match="classification_review_required"):
        app.analyze(uuid4())
    repository.enqueue.assert_not_called()
    reviewed = DatasetDefinition.model_validate(
        {"fields": [{**fields[0], "classification_suggested": False}]}
    )
    repository.draft_definition.return_value = reviewed
    app.analyze(uuid4())
    repository.enqueue.assert_called_once()


def test_a_text_column_with_empty_or_oversized_values_is_never_offered_as_an_enum() -> None:
    from agent_platform_api.datasets.domain import DatasetDefinition as Definition

    structure = {
        "primary_key": [],
        "columns": [
            column("remark", "text", stats={"distinct": 2.0, "common_values": ["", "加急"]}),
            column("note", "text", stats={"distinct": 2.0, "common_values": ["x" * 81, "y"]}),
            column("tag", "text", stats={"distinct": 2.0, "common_values": ["a", "b"]}),
        ],
    }
    fields, _ = suggest_fields(structure, catalog_fields(structure))
    by = {f["source_name"]: f for f in fields}
    assert by["remark"]["type"] == "text" and "enum_values" not in by["remark"]
    assert by["note"]["type"] == "text" and by["tag"]["type"] == "enum"
    Definition.model_validate({"fields": fields})  # the whole suggested draft is a valid definition
    assert enum_values_of(column("s", "enum", enum_values=["a", "", "b"])) == ["a", "b"]


def test_a_failed_job_records_the_exception_type_and_validated_paths_without_values() -> None:
    from pydantic import ValidationError

    from agent_platform_api.datasets.worker import safe_failure

    try:
        DatasetDefinition.model_validate({"fields": [{"source_name": "s", "label": "s", "type": "enum", "enum_values": ["secret-value", ""]}]})
    except ValidationError as error:
        code, detail = safe_failure(error)
    assert code == "definition_invalid"
    assert detail[0]["exception"] == "ValidationError" and detail[0]["path"] == "fields.0"
    assert "secret-value" not in str(detail) and detail[0]["message"]
    assert safe_failure(RuntimeError("password=hunter2")) == ("RuntimeError", [{"exception": "RuntimeError"}])
    from agent_platform_api.datasets.domain import DatasetError

    assert safe_failure(DatasetError("snapshot_required")) == ("snapshot_required", [{"exception": "DatasetError"}])
