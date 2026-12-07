"""Save-time checks of a 问数 model against the referenced dataset definitions."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping

from agent_platform_api.datasets.domain import DatasetDefinition

from .domain import DataQaModel, ProcessSource, process_column_types, split_field
from .engine import QaError, descendants

MESSAGES = {
    "duplicate_alias": "数据集别名重复",
    "duplicate_metric": "指标名称重复",
    "relation_alias_unknown": "引用关系里的数据集别名不存在，或指向了自己",
    "process_source_duplicate": "同一个业务的同一种流程数据只能引用一次",
    "relation_type_mismatch": "关联字段的类型与被引用的键不一致",
    "relation_arity_mismatch": "关联字段的个数与被引用数据集的主键不一致",
    "process_field_unknown": "引用的流程字段不在已固定的字段清单里",
    "process_relation_unsupported": "流程数据之间不能直接建立引用关系",
    "process_target_by_instance_id_only": (
        "数据集只能按流程实例编号关联到流程实例，流程表单字段不能作为被引用的一方"
    ),
    "metric_dataset_unknown": "指标所属的数据集别名不存在",
    "metric_field_invalid": "指标的字段必须写成“数据集别名.字段源名称”，且数据集已选用",
    "time_field_invalid": "指标的时间字段必须写成“数据集别名.字段源名称”，且数据集已选用",
    "filter_field_invalid": "指标过滤的字段必须写成“数据集别名.字段源名称”，且数据集已选用",
    "row_rule_field_invalid": "行级规则的字段必须写成“数据集别名.字段源名称”，且数据集已选用",
    "synonym_target_invalid": "同义词的目标必须是已有指标，或“数据集别名.字段源名称”",
    "negative_example_has_expected": "无法回答的反例不能带期望选择",
    "example_metric_unknown": "示例的期望选择里有不存在的指标",
    "example_group_by_invalid": "示例的期望分组必须写成“数据集别名.字段源名称”",
    "example_filter_invalid": "示例的期望过滤字段必须写成“数据集别名.字段源名称”",
    "ratio_part_invalid": "比率指标的分子、分母必须是同一数据集下的非比率指标",
    "metric_field_unknown": "指标的字段在数据集中不存在",
    "metric_field_unreachable": "指标的字段不在所属数据集或其引用的数据集中",
    "time_field_unknown": "时间字段在数据集中不存在",
    "time_field_unreachable": "时间字段不在指标所属数据集或其引用的数据集中",
    "filter_field_unknown": "过滤字段在数据集中不存在",
    "filter_field_unreachable": "过滤字段不在指标所属数据集或其引用的数据集中",
    "row_rule_field_unknown": "行级规则的字段在数据集中不存在",
    "synonym_field_unknown": "同义词指向的字段在数据集中不存在",
    "relation_field_unknown": "引用关系的字段在来源数据集中不存在",
    "relation_cycle": "引用关系出现了循环",
    "relation_ambiguous": "同一个数据集经多条路径被引用，请保留一条关系",
}


def describe(codes: list[str]) -> str:
    return "；".join(MESSAGES.get(code.partition(":")[0], code) + _where(code) for code in codes)


def _where(code: str) -> str:
    return "（" + code.partition(":")[2] + "）" if ":" in code else ""


def reference_problems(
    model: DataQaModel, definitions: Mapping[str, DatasetDefinition]
) -> list[str]:
    """Codes `<code>:<where>` for references that point nowhere; datasets whose definition is
    not available (unconfirmed revision) are skipped here and caught by readiness."""
    try:
        below = descendants(model)
    except QaError as error:
        return [error.code]
    problems: list[str] = []

    process_columns = {p.alias: set(process_column_types(p)) for p in model.processes}

    def names(alias: str) -> set[str] | None:
        if alias in process_columns:
            return process_columns[alias]
        found = definitions.get(alias)
        return None if found is None else {f.source_name for f in found.fields}

    def check(reference: str, home: str | None, kind: str, label: str) -> None:
        alias, name = split_field(reference)
        known = names(alias)
        if known is not None and name not in known:
            problems.append(f"{kind}_unknown:{label}")
        elif home is not None and alias != home and alias not in below.get(home, []):
            problems.append(f"{kind}_unreachable:{label}")

    for relation in model.relations:
        known = names(relation.from_alias)
        if known is not None and any(f not in known for f in relation.from_fields):
            problems.append(f"relation_field_unknown:{relation.from_alias}→{relation.to_alias}")
    for metric in model.metrics:
        if metric.field:
            check(metric.field, metric.dataset, "metric_field", metric.name)
        if metric.time_field:
            check(metric.time_field, metric.dataset, "time_field", metric.name)
        for item in metric.filters:
            check(item.field, metric.dataset, "filter_field", metric.name)
    for rule in model.row_rules:
        check(rule.field, None, "row_rule_field", rule.field)
    for synonym in model.synonyms:
        if synonym.target_kind == "dimension":
            check(synonym.target.partition("__")[0], None, "synonym_field", synonym.term)
    return problems


def process_fingerprint(source: ProcessSource) -> str:
    """The pin of a process source: grain, business version set and pinned field columns/types."""
    shape = {
        "grain": source.grain,
        "versions": sorted(str(v) for v in source.version_ids),
        "fields": sorted((f.field_id, f.column, f.type) for f in source.fields),
    }
    return hashlib.sha256(json.dumps(shape, sort_keys=True).encode()).hexdigest()


def check_process_structure(source: ProcessSource, current: list[dict[str, str]]) -> None:
    """`current` are the process view's columns (`view_catalog.columns`): every pinned field must
    still exist with the same column and type, or the model must be updated."""
    now = {c["field_id"]: (c["column"], c["field_type"]) for c in current}
    for field in source.fields:
        if now.get(field.field_id) != (field.column, field.type):
            raise QaError("process_structure_changed", "流程数据结构已变化，请更新问数模型")
