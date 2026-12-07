# ruff: noqa: E501
"""STAGE-E6 model content: process sources are additive, pinned, and follow the relation rules."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.dataqa.domain import DataQaModel, ProcessSource
from agent_platform_api.dataqa.validation import MESSAGES

BUSINESS = uuid4()
VERSION = uuid4()
FINGERPRINT = "a" * 64


def process(alias: str = "pr", grain: str = "instance", **extra: Any) -> dict[str, Any]:
    return {
        "alias": alias,
        "business_id": str(BUSINESS if grain == "instance" else uuid4()),
        "grain": grain,
        "version_ids": [str(VERSION)],
        "fields": [
            {"field_id": "fld-1", "column": "f_device_no", "label": "设备编号", "type": "text"},
            {
                "field_id": "fld-2",
                "column": "f_cost",
                "label": "费用",
                "type": "decimal",
                "classification": "Sensitive",
            },
        ],
        "fingerprint": FINGERPRINT,
    } | extra


def model(**parts: Any) -> dict[str, Any]:
    base: dict[str, Any] = {
        "datasets": [{"alias": "eq", "dataset_id": str(uuid4()), "revision": 1}],
        "processes": [process()],
    }
    return base | parts


def code(content: dict[str, Any]) -> str:
    with pytest.raises(ValidationError) as caught:
        DataQaModel.model_validate(content)
    return str(caught.value.errors()[0]["ctx"]["error"])


def test_a_model_without_processes_serialises_exactly_as_before() -> None:
    content = DataQaModel.model_validate({"datasets": model()["datasets"]})
    assert (
        "processes" not in content.model_dump(mode="json", exclude_defaults=False)
        or not content.processes
    )
    assert "processes" not in content.model_dump(mode="json", exclude_none=True)


def test_a_process_source_is_pinned_and_round_trips() -> None:
    content = DataQaModel.model_validate(model())
    source = content.processes[0]
    assert isinstance(source, ProcessSource) and source.fields[1].classification == "Sensitive"
    assert DataQaModel.model_validate(content.model_dump(mode="json")) == content


def test_relations_follow_the_direction_rules() -> None:
    ok = model(relations=[{"from_alias": "pr", "from_fields": ["f_device_no"], "to_alias": "eq"}])
    assert (
        DataQaModel.model_validate(ok).relations[0].to_alias == "eq"
    )  # process is the "many" side
    by_instance = model(
        relations=[{"from_alias": "eq", "from_fields": ["process_no"], "to_alias": "pr"}]
    )
    assert DataQaModel.model_validate(by_instance)  # dataset -> process only by instance id
    assert (
        code(model(relations=[{"from_alias": "eq", "from_fields": ["a", "b"], "to_alias": "pr"}]))
        == "process_target_by_instance_id_only"
    )
    node = model(
        processes=[process(grain="node")],
        relations=[{"from_alias": "eq", "from_fields": ["x"], "to_alias": "pr"}],
    )
    assert code(node) == "process_target_by_instance_id_only"
    two = model(
        processes=[process(), process("pr2", "node")],
        relations=[{"from_alias": "pr", "from_fields": ["f_device_no"], "to_alias": "pr2"}],
    )
    assert code(two) == "process_relation_unsupported"
    assert (
        code(
            model(relations=[{"from_alias": "pr", "from_fields": ["f_nowhere"], "to_alias": "eq"}])
        )
        == "process_field_unknown"
    )


def test_references_may_use_process_columns_and_nothing_else() -> None:
    metric = {
        "name": "cost_total",
        "label": "费用合计",
        "kind": "sum",
        "dataset": "pr",
        "field": "pr.f_cost",
    }
    assert DataQaModel.model_validate(model(metrics=[metric])).metrics[0].dataset == "pr"
    assert code(model(metrics=[metric | {"field": "pr.f_missing"}])) == "process_field_unknown"
    node_metric = metric | {"name": "handled", "kind": "count", "field": None, "dataset": "pn"}
    nodes = model(processes=[process("pn", "node")], metrics=[node_metric])
    assert DataQaModel.model_validate(nodes)
    rule = {
        "subject": {"kind": "person", "id": str(uuid4())},
        "field": "pr.f_device_no",
        "values": ["D1"],
    }
    assert DataQaModel.model_validate(
        model(row_rules=[rule])
    )  # row rules may target process columns


def test_aliases_and_sources_are_unique() -> None:
    assert code(model(processes=[process("eq")])) == "duplicate_alias"
    assert code(model(processes=[process(), process("other")])) == "process_source_duplicate"


def test_pins_are_required_and_malformed_pins_are_refused() -> None:
    with pytest.raises(ValidationError):
        DataQaModel.model_validate(model(processes=[process(version_ids=[])]))
    with pytest.raises(ValidationError):
        DataQaModel.model_validate(model(processes=[process(fingerprint="xyz")]))


def test_every_new_code_has_chinese_copy() -> None:
    for name in (
        "process_source_duplicate",
        "process_field_unknown",
        "process_relation_unsupported",
        "process_target_by_instance_id_only",
    ):
        assert any("\u4e00" <= c <= "\u9fff" for c in MESSAGES[name])


# -- virtual definitions of process aliases: reference, relation and type checks ----------------------
def definition(fields: list[tuple[str, str]], key: list[str]) -> Any:
    from agent_platform_api.datasets.domain import DatasetDefinition

    return DatasetDefinition.model_validate(
        {
            "fields": [{"source_name": n, "label": n, "type": t} for n, t in fields],
            "primary_key": key,
        }
    )


EQUIPMENT = definition([("device_no", "text"), ("site", "text")], ["device_no"])
ORDERS = definition(
    [("order_no", "text"), ("instance_ref", "text"), ("qty", "integer")], ["order_no"]
)


def test_relation_problems_use_the_virtual_definition_of_the_process_alias() -> None:
    from agent_platform_api.dataqa.domain import relation_problems

    link = {"from_alias": "pr", "from_fields": ["f_device_no"], "to_alias": "eq"}
    assert (
        relation_problems(
            DataQaModel.model_validate(model(relations=[link])), {"eq": EQUIPMENT}, {}
        )
        == {}
    )
    wrong = link | {"from_fields": ["f_cost"]}  # decimal against a text key
    problems = relation_problems(
        DataQaModel.model_validate(model(relations=[wrong])), {"eq": EQUIPMENT}, {}
    )
    assert problems == {("pr", "eq"): ["relation_type_mismatch"]}
    by_instance = {"from_alias": "eq", "from_fields": ["instance_ref"], "to_alias": "pr"}
    ok = DataQaModel.model_validate(model(relations=[by_instance]))
    assert relation_problems(ok, {"eq": ORDERS}, {}) == {}
    number = {"eq": definition([("instance_ref", "integer"), ("k", "text")], ["k"])}
    assert relation_problems(ok, number, {}) == {("eq", "pr"): ["relation_type_mismatch"]}


def test_reference_problems_know_process_columns_and_reachability() -> None:
    from agent_platform_api.dataqa.validation import reference_problems

    metric = {
        "name": "cost_total",
        "label": "费用",
        "kind": "sum",
        "dataset": "pr",
        "field": "pr.f_cost",
    }
    link = {"from_alias": "pr", "from_fields": ["f_device_no"], "to_alias": "eq"}
    good = DataQaModel.model_validate(model(metrics=[metric], relations=[link]))
    assert reference_problems(good, {"eq": EQUIPMENT}) == []
    reach = metric | {"name": "sites", "dataset": "eq", "field": "pr.f_cost"}
    bad = DataQaModel.model_validate(model(metrics=[reach], relations=[link]))
    assert reference_problems(bad, {"eq": EQUIPMENT}) == ["metric_field_unreachable:sites"]


def test_suggestions_propose_process_field_to_dataset_key_by_name_and_type() -> None:
    from agent_platform_api.dataqa.domain import suggest_relations

    content = DataQaModel.model_validate(model())
    found = suggest_relations(content, {"eq": EQUIPMENT})
    assert [(r.from_alias, r.from_fields, r.to_alias) for r in found] == [
        ("pr", ("f_device_no",), "eq")
    ]


def test_structure_changes_of_the_pinned_process_fields_are_refused() -> None:
    from agent_platform_api.dataqa.engine import QaError
    from agent_platform_api.dataqa.validation import check_process_structure, process_fingerprint

    source = DataQaModel.model_validate(model()).processes[0]
    current = [
        {"field_id": "fld-1", "column": "f_device_no", "field_type": "text"},
        {"field_id": "fld-2", "column": "f_cost", "field_type": "decimal"},
        {"field_id": "fld-3", "column": "f_new", "field_type": "text"},
    ]
    check_process_structure(source, current)  # added fields do not matter
    for broken in (
        current[:1],
        [current[0], current[1] | {"field_type": "text"}],
        [current[0], current[1] | {"column": "f_amount"}],
    ):
        with pytest.raises(QaError) as caught:
            check_process_structure(source, broken)
        assert (
            caught.value.code == "process_structure_changed"
            and "流程数据结构已变化" in caught.value.message
        )
    assert len(process_fingerprint(source)) == 64 and process_fingerprint(
        source
    ) == process_fingerprint(source)


def test_scoped_process_sql_is_the_audited_subquery_narrowed_to_pinned_columns() -> None:
    from agent_platform_api.analytics.execution import BusinessCatalog
    from agent_platform_api.analytics.scope import ProcessScope, VersionScope
    from agent_platform_api.analytics.semantic import FieldDef
    from agent_platform_api.dataqa.engine import QaError
    from agent_platform_api.dataqa.process_sql import scoped_process_sql

    source = DataQaModel.model_validate(model()).processes[0]
    catalog = BusinessCatalog(
        BUSINESS,
        (VERSION,),
        (
            FieldDef("f_device_no", "fld-1", "text", "设备编号", False),
            FieldDef("f_cost", "fld-2", "decimal", "费用", False),
        ),
        {"review": ("fld-2",)},
        {"review": "审核"},
        False,
        False,
    )
    columns = [
        {"field_id": "fld-1", "column": "f_device_no", "field_type": "text"},
        {"field_id": "fld-2", "column": "f_cost", "field_type": "decimal"},
    ]
    caller = uuid4()
    member = ProcessScope(
        BUSINESS, uuid4(), caller, False, (VersionScope(VERSION, "participant", "own_nodes"),)
    )
    text = scoped_process_sql(source, member, catalog, frozenset({"review"}), False, columns)
    assert text.startswith("SELECT s.instance_id") and "s.f_cost" in text
    assert f"user_id = '{caller}'" in text  # participants only
    assert "CASE WHEN" in text  # a visible field is still masked per instance
    assert "NULL AS f_device_no" in text  # a field of a node the caller did not handle is NULL
    admin = ProcessScope(
        BUSINESS, uuid4(), caller, True, (VersionScope(VERSION, "all", "all_nodes"),)
    )
    assert "CASE WHEN" not in scoped_process_sql(
        source, admin, catalog, frozenset(), False, columns
    )
    with pytest.raises(QaError) as caught:
        scoped_process_sql(source, member, catalog, frozenset(), False, columns[:1])
    assert caught.value.code == "process_structure_changed"
    node = DataQaModel.model_validate(model(processes=[process(grain="node")])).processes[0]
    with pytest.raises(QaError):
        scoped_process_sql(node, member, catalog, frozenset(), False, columns)
