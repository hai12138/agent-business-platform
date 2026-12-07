# ruff: noqa: E501
"""STAGE-E6 execution shape: a process alias is a platform-built SELECT standing in for its flat view."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from agent_platform_api.analytics.multi_scope import Condition, Scope, ScopeInjector
from agent_platform_api.dataqa.domain import DataQaModel
from agent_platform_api.dataqa.engine import DatasetFacts, flat_view
from agent_platform_api.dataqa.process_exec import (
    flatten_analytics_select,
    kinds_for,
    process_facts,
)
from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.storage import TableInfo

BUSINESS = uuid4()
SUBQUERY = "SELECT instance_id, applicant_id, f_device_no, f_cost FROM analytics_views.p_x p WHERE p.version_id = 'v'"


def content(relations: list[dict[str, Any]]) -> DataQaModel:
    return DataQaModel.model_validate(
        {
            "datasets": [{"alias": "eq", "dataset_id": str(uuid4()), "revision": 1}],
            "processes": [
                {
                    "alias": "pr",
                    "business_id": str(BUSINESS),
                    "grain": "instance",
                    "version_ids": [str(uuid4())],
                    "fingerprint": "a" * 64,
                    "fields": [
                        {
                            "field_id": "f1",
                            "column": "f_device_no",
                            "label": "设备编号",
                            "type": "text",
                        },
                        {"field_id": "f2", "column": "f_cost", "label": "费用", "type": "decimal"},
                    ],
                }
            ],
            "relations": relations,
        }
    )


def stored(alias: str, fields: list[tuple[str, str]], key: str) -> DatasetFacts:
    definition = DatasetDefinition.model_validate(
        {
            "fields": [{"source_name": n, "label": n, "type": t} for n, t in fields],
            "primary_key": [key],
        }
    )
    columns = {n: {"column": "c_" + n, "type": t, "active": True} for n, t in fields}
    return DatasetFacts(alias, definition, TableInfo("ext", "t_" + alias, 1, columns))


EQUIPMENT = stored("eq", [("device_no", "text"), ("site", "text")], "device_no")
PROCESS_BASE = [{"from_alias": "pr", "from_fields": ["f_device_no"], "to_alias": "eq"}]


def test_process_facts_are_a_virtual_definition_keyed_by_instance_id() -> None:
    facts = process_facts(content(PROCESS_BASE).processes[0])
    assert facts.definition.primary_key == ("instance_id",) or list(
        facts.definition.primary_key
    ) == ["instance_id"]
    assert facts.table.table == "p_pr" and facts.table.columns["f_cost"] == {
        "column": "f_cost",
        "type": "decimal",
        "active": True,
    }
    assert next(f for f in facts.definition.fields if f.source_name == "f_cost").label == "费用"


def test_process_base_joins_the_dataset_many_to_one_with_deleted_rows_excluded() -> None:
    model = content(PROCESS_BASE)
    facts = {"pr": process_facts(model.processes[0]), "eq": EQUIPMENT}
    sql = flatten_analytics_select("pr", model, facts, {"pr": SUBQUERY}).sql(dialect="postgres")
    assert "FROM (SELECT instance_id" in sql and ") AS pr LEFT JOIN" in sql
    assert (
        'LEFT JOIN "ext"."t_eq" AS "eq" ON "pr"."f_device_no" = "eq"."c_device_no" AND "eq"."_deleted_at" IS NULL'
        in sql
    )
    assert '"pr"."f_cost" AS "pr_f_cost"' in sql and '"eq"."c_site" AS "eq_site"' in sql
    assert 'CAST(NULL AS TIMESTAMPTZ) AS "pr_loadedat"' in sql
    assert '"pr"."_deleted_at"' not in sql  # the process side is scoped by its own subquery


def test_dataset_base_joins_the_process_by_instance_id_and_filters_deleted_rows() -> None:
    orders = stored("eq", [("order_no", "text"), ("instance_ref", "text")], "order_no")
    model = content([{"from_alias": "eq", "from_fields": ["instance_ref"], "to_alias": "pr"}])
    facts = {"pr": process_facts(model.processes[0]), "eq": orders}
    sql = flatten_analytics_select("eq", model, facts, {"pr": SUBQUERY}).sql(dialect="postgres")
    assert 'FROM "ext"."t_eq" AS "eq" LEFT JOIN (SELECT instance_id' in sql
    assert 'ON "eq"."c_instance_ref" = CAST("pr"."instance_id" AS TEXT)' in sql
    assert 'WHERE "eq"."_deleted_at" IS NULL' in sql and '"eq"."_synced_at" AS "eq_loadedat"' in sql


def test_kinds_cover_the_flattened_columns_of_stored_aliases() -> None:
    model = content([])
    assert kinds_for("eq", model, {"eq": EQUIPMENT}) == {
        "eq_device_no": "text",
        "eq_site": "text",
        "eq_loadedat": "datetime",
    }


def test_row_rules_on_process_columns_are_injected_through_the_sources_mechanism() -> None:
    model = content(PROCESS_BASE)
    facts = {"pr": process_facts(model.processes[0]), "eq": EQUIPMENT}
    select = flatten_analytics_select("pr", model, facts, {"pr": SUBQUERY})
    view = flat_view("pr")
    injector = ScopeInjector(
        "qa_x",
        {view},
        {view: Scope((Condition("pr_f_device_no", "in", ["D1", "D2"]),))},
        sources={view: select},
    )
    rewritten = injector.rewrite(f'SELECT count(*) AS n FROM qa_x."{view}"')
    assert (
        "pr_f_device_no" in rewritten and "'D1'" in rewritten and "analytics_views.p_x" in rewritten
    )
    assert "qa_x" not in rewritten  # the static flat view is replaced by the platform-built select


def test_kinds_include_process_members_from_the_facts() -> None:
    model = content(PROCESS_BASE)
    facts = {"pr": process_facts(model.processes[0]), "eq": EQUIPMENT}
    kinds = kinds_for("pr", model, facts)
    assert kinds["pr_f_cost"] == "decimal" and kinds["eq_site"] == "text"
    assert kinds["pr_started_at"] == "datetime" and kinds["pr_loadedat"] == "datetime"


def test_ai_drafting_dictionary_describes_process_fields_without_values() -> None:
    from agent_platform_api.dataqa.drafting import draft_description
    from agent_platform_api.dataqa.process_exec import process_definition

    model = content(PROCESS_BASE)
    source = model.processes[0]
    described = draft_description(
        model, {"eq": EQUIPMENT.definition, "pr": process_definition(source)}, {"eq": "设备台账"}
    )
    entry = next(d for d in described["datasets"] if d["alias"] == "pr")
    assert entry["name"] == "流程数据（每个流程实例一行）" and entry["primary_key"] == [
        "instance_id"
    ]
    fields = {f["reference"]: f for f in entry["fields"]}
    assert fields["pr.f_cost"]["label"] == "费用" and fields["pr.f_cost"]["type"] == "decimal"
    assert "pr.status_label" in fields
    assert set(fields["pr.f_cost"]) == {
        "reference",
        "label",
        "type",
        "unit",
        "role",
        "classification",
        "enum_values",
    }
