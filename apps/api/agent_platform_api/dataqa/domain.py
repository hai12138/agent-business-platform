"""问数模型 content (frozen with the data_qa business version) and its deterministic helpers."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.relations import TargetSync, category, validate_relation

ALIAS = r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$"
NAME = r"^[a-z][a-z0-9]*(?:_[a-z0-9]+)*$"
METRIC_KINDS = ("count", "count_distinct", "sum", "avg", "max", "min", "ratio")
GRAINS = ("day", "week", "month", "quarter", "year")
OPERATORS = ("eq", "ne", "lt", "lte", "gt", "gte", "in")


class Content(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, str_strip_whitespace=True
    )


class ModelDataset(Content):
    alias: str = Field(pattern=ALIAS, max_length=30)
    dataset_id: UUID
    revision: int = Field(ge=1)


class ModelRelation(Content):
    from_alias: str = Field(pattern=ALIAS, max_length=30)
    from_fields: tuple[str, ...] = Field(min_length=1, max_length=4)
    to_alias: str = Field(pattern=ALIAS, max_length=30)


class MetricFilter(Content):
    field: str = Field(min_length=1, max_length=200)
    op: Literal["eq", "ne", "lt", "lte", "gt", "gte", "in"]
    value: str | int | float | bool | tuple[str | int | float, ...]


class ModelMetric(Content):
    name: str = Field(pattern=NAME, min_length=2, max_length=40)
    label: str = Field(min_length=1, max_length=80)
    kind: Literal["count", "count_distinct", "sum", "avg", "max", "min", "ratio"]
    dataset: str = Field(pattern=ALIAS, max_length=30)
    field: str | None = Field(default=None, max_length=200)
    numerator: str | None = Field(default=None, pattern=NAME, min_length=2, max_length=40)
    denominator: str | None = Field(default=None, pattern=NAME, min_length=2, max_length=40)
    filters: tuple[MetricFilter, ...] = Field(default=(), max_length=10)
    time_field: str | None = Field(default=None, max_length=200)
    description: str = Field(default="", max_length=200)

    @model_validator(mode="after")
    def _shape(self) -> ModelMetric:
        if self.kind == "ratio":
            if not (self.numerator and self.denominator):
                raise ValueError("ratio_needs_numerator_and_denominator")
        elif self.kind != "count" and not self.field:
            raise ValueError("measure_field_required")
        return self


class Synonym(Content):
    term: str = Field(min_length=1, max_length=40)
    target_kind: Literal["metric", "dimension"]
    target: str = Field(min_length=1, max_length=200)


class ExpectedSelection(Content):
    """What a correct answer selects: metrics, group-by, typed filters, optional time range."""

    metrics: tuple[str, ...] = Field(min_length=1, max_length=10)
    group_by: tuple[str, ...] = Field(default=(), max_length=5)
    filters: tuple[MetricFilter, ...] = Field(default=(), max_length=10)
    start: str | None = Field(default=None, max_length=40, exclude_if=lambda value: value is None)
    end: str | None = Field(default=None, max_length=40, exclude_if=lambda value: value is None)


class Example(Content):
    question: str = Field(min_length=1, max_length=300)
    negative: bool = False
    expected: ExpectedSelection | None = Field(default=None, exclude_if=lambda value: value is None)


class RowRuleSubject(Content):
    kind: Literal["person", "org_unit", "unit_leader"]
    id: UUID
    include_descendants: bool = True


class RowRule(Content):
    subject: RowRuleSubject
    field: str = Field(min_length=1, max_length=200)  # "<alias>.<source_name>"
    values: tuple[str | int, ...] = Field(min_length=1, max_length=500)


PROCESS_INSTANCE_COLUMNS = (
    "instance_id", "applicant_id", "applicant_unit_name", "status_label", "workflow_state",
    "current_node_name", "source", "started_at", "completed_at", "duration_seconds",
)  # fmt: skip
PROCESS_NODE_COLUMNS = (
    "task_id", "instance_id", "node_id", "node_name", "state", "handler_id", "started_at",
    "completed_at", "duration_seconds", "return_count", "transfer_count",
)  # fmt: skip


class ProcessField(Content):
    """One pinned form field of a Business, as a column of the process view (never a value)."""

    field_id: str = Field(min_length=1, max_length=80)
    column: str = Field(pattern=r"^f_[a-z0-9_]{1,60}$", max_length=63)
    label: str = Field(min_length=1, max_length=80)
    type: Literal["text", "integer", "decimal", "boolean", "date", "datetime", "enum"]
    classification: Literal["Public", "Internal", "Sensitive", "Restricted"] = "Internal"


class ProcessSource(Content):
    """Optional reference to a tenant Business's process data, pinned when the model is frozen."""

    alias: str = Field(pattern=ALIAS, max_length=30)
    business_id: UUID
    grain: Literal["instance", "node"]
    version_ids: tuple[UUID, ...] = Field(min_length=1, max_length=50)
    fields: tuple[ProcessField, ...] = Field(default=(), max_length=200)
    fingerprint: str = Field(pattern=r"^[0-9a-f]{64}$")

    def columns(self) -> set[str]:
        fixed = PROCESS_INSTANCE_COLUMNS if self.grain == "instance" else PROCESS_NODE_COLUMNS
        return set(fixed) | {f.column for f in self.fields}


class DataQaModel(Content):
    datasets: tuple[ModelDataset, ...] = Field(default=(), max_length=20)
    relations: tuple[ModelRelation, ...] = Field(default=(), max_length=40)
    metrics: tuple[ModelMetric, ...] = Field(default=(), max_length=100)
    synonyms: tuple[Synonym, ...] = Field(default=(), max_length=200)
    examples: tuple[Example, ...] = Field(default=(), max_length=200)
    row_rules: tuple[RowRule, ...] = Field(default=(), max_length=200)
    processes: tuple[ProcessSource, ...] = Field(
        default=(), max_length=5, exclude_if=lambda value: not value
    )
    cache_seconds: int = Field(default=60, ge=0, le=3600, exclude_if=lambda value: value == 60)

    @model_validator(mode="after")
    def _consistent(self) -> DataQaModel:
        dataset_aliases = {d.alias for d in self.datasets}
        process_by_alias = {p.alias: p for p in self.processes}
        aliases = dataset_aliases | set(process_by_alias)
        if len(dataset_aliases) != len(self.datasets) or len(aliases) != len(self.datasets) + len(
            self.processes
        ):
            raise ValueError("duplicate_alias")
        businesses = [(p.business_id, p.grain) for p in self.processes]
        if len(set(businesses)) != len(businesses):
            raise ValueError("process_source_duplicate")
        names = [m.name for m in self.metrics]
        if len(set(names)) != len(names):
            raise ValueError("duplicate_metric")

        def reference(value: str | None, code: str) -> None:
            alias, dot, name = (value or "").partition(".")
            if not dot or not name or alias not in aliases:
                raise ValueError(code)
            process = process_by_alias.get(alias)
            if process is not None and name not in process.columns():
                raise ValueError("process_field_unknown")

        for relation in self.relations:
            if relation.from_alias not in aliases or relation.to_alias not in aliases:
                raise ValueError("relation_alias_unknown")
            if relation.from_alias == relation.to_alias:
                raise ValueError("relation_alias_unknown")
            target = process_by_alias.get(relation.to_alias)
            if target is not None:
                if relation.from_alias in process_by_alias:
                    raise ValueError("process_relation_unsupported")
                if target.grain != "instance" or len(relation.from_fields) != 1:
                    raise ValueError("process_target_by_instance_id_only")
            elif relation.from_alias in process_by_alias:
                source = process_by_alias[relation.from_alias]
                if not set(relation.from_fields) <= source.columns():
                    raise ValueError("process_field_unknown")
        simple = {m.name: m for m in self.metrics if m.kind != "ratio"}
        for metric in self.metrics:
            if metric.dataset not in aliases:
                raise ValueError("metric_dataset_unknown")
            if metric.field is not None:
                reference(metric.field, "metric_field_invalid")
            if metric.time_field is not None:
                reference(metric.time_field, "time_field_invalid")
            for item in metric.filters:
                reference(item.field, "filter_field_invalid")
            if metric.kind == "ratio":
                parts = [simple.get(metric.numerator or ""), simple.get(metric.denominator or "")]
                if any(p is None or p.dataset != metric.dataset for p in parts):
                    raise ValueError("ratio_part_invalid")
        for example in self.examples:
            if example.expected is None:
                continue
            if example.negative:
                raise ValueError("negative_example_has_expected")
            if any(name not in names for name in example.expected.metrics):
                raise ValueError("example_metric_unknown")
            for group in example.expected.group_by:
                reference(group.partition("__")[0], "example_group_by_invalid")
            for condition in example.expected.filters:
                reference(condition.field, "example_filter_invalid")
        for rule in self.row_rules:
            reference(rule.field, "row_rule_field_invalid")
        for synonym in self.synonyms:
            if synonym.target_kind == "metric":
                if synonym.target not in names:
                    raise ValueError("synonym_target_invalid")
            else:
                reference(synonym.target.partition("__")[0], "synonym_target_invalid")
        return self


_FIXED_TYPES = {
    "instance": {
        "instance_id": "text", "applicant_id": "text", "applicant_unit_name": "text",
        "status_label": "text", "workflow_state": "text", "current_node_name": "text",
        "source": "text", "started_at": "datetime", "completed_at": "datetime",
        "duration_seconds": "decimal",
    },
    "node": {
        "task_id": "text", "instance_id": "text", "node_id": "text", "node_name": "text",
        "state": "text", "handler_id": "text", "started_at": "datetime",
        "completed_at": "datetime", "duration_seconds": "decimal", "return_count": "integer",
        "transfer_count": "integer",
    },
}  # fmt: skip


def process_column_types(source: ProcessSource) -> dict[str, str]:
    """column -> field type of the virtual definition of a process alias (pinned fields + the
    fixed instance / node columns); the key is `instance_id` (instance) or `task_id` (node)."""
    return _FIXED_TYPES[source.grain] | {f.column: f.type for f in source.fields}


def process_key(source: ProcessSource) -> str:
    return "instance_id" if source.grain == "instance" else "task_id"


def split_field(reference: str) -> tuple[str, str]:
    alias, _, name = reference.partition(".")
    return alias, name


def dimensions(
    model: DataQaModel, definitions: Mapping[str, DatasetDefinition]
) -> list[tuple[str, str, str]]:
    """(alias, source name, kind) of queryable dimensions: role=dimension fields and time fields."""
    found: list[tuple[str, str, str]] = []
    for dataset in model.datasets:
        definition = definitions.get(dataset.alias)
        if definition is None:
            continue
        for field in definition.fields:
            if field.type in ("date", "datetime"):
                found.append((dataset.alias, field.source_name, "time"))
            elif field.role == "dimension":
                found.append((dataset.alias, field.source_name, "category"))
    return found


def suggest_relations(
    model: DataQaModel, definitions: Mapping[str, DatasetDefinition]
) -> list[ModelRelation]:
    """Deterministic proposals: a field named like the target's single primary key, same type
    category, not already related, never to itself. No model call."""
    existing = {(r.from_alias, r.to_alias) for r in model.relations}
    found: list[ModelRelation] = []
    for target in model.datasets:
        target_definition = definitions.get(target.alias)
        if target_definition is None or len(target_definition.primary_key) != 1:
            continue
        key = target_definition.primary_key[0]
        key_type = category(next(f.type for f in target_definition.fields if f.source_name == key))
        for process in model.processes:
            if (process.alias, target.alias) in existing:
                continue
            for column, kind in process_column_types(process).items():
                if column.removeprefix("f_") == key and category(kind) == key_type:
                    found.append(
                        ModelRelation(
                            from_alias=process.alias, from_fields=(column,), to_alias=target.alias
                        )
                    )
        for source in model.datasets:
            if source.alias == target.alias or (source.alias, target.alias) in existing:
                continue
            definition = definitions.get(source.alias)
            if definition is None:
                continue
            for field in definition.fields:
                if field.source_name == key and category(field.type) == key_type:
                    found.append(
                        ModelRelation(
                            from_alias=source.alias, from_fields=(key,), to_alias=target.alias
                        )
                    )
    return found


def _process_relation_codes(
    relation: ModelRelation,
    processes: Mapping[str, ProcessSource],
    definitions: Mapping[str, DatasetDefinition],
) -> list[str]:
    """A process form field may equal a dataset's primary key (process is the "many" side); a
    dataset field may equal a process instance id. Type categories must match."""
    if relation.to_alias in processes:
        field = next(
            (
                f
                for f in definitions.get(relation.from_alias, _NO_DEFINITION).fields
                if f.source_name == relation.from_fields[0]
            ),
            None,
        )
        if field is None:
            return ["relation_field_unknown"]
        return [] if category(field.type) == category("text") else ["relation_type_mismatch"]
    source = processes[relation.from_alias]
    target = definitions.get(relation.to_alias)
    if target is None or not target.primary_key:
        return ["target_without_primary_key"]
    if len(relation.from_fields) != len(target.primary_key):
        return ["relation_arity_mismatch"]
    types = process_column_types(source)
    keys = {f.source_name: f.type for f in target.fields}
    for column, key in zip(relation.from_fields, target.primary_key, strict=True):
        if column not in types:
            return ["relation_field_unknown"]
        if category(types[column]) != category(keys[key]):
            return ["relation_type_mismatch"]
    return []


class _NoDefinition:
    fields: tuple[()] = ()


_NO_DEFINITION = _NoDefinition()


def relation_problems(
    model: DataQaModel,
    definitions: Mapping[str, DatasetDefinition],
    syncs: Mapping[str, TargetSync | None],
) -> dict[tuple[str, str], list[str]]:
    """Invalid relations by (from alias, to alias) with their reason codes (validate_relation)."""
    problems: dict[tuple[str, str], list[str]] = {}
    processes = {p.alias: p for p in model.processes}
    for relation in model.relations:
        if relation.from_alias in processes or relation.to_alias in processes:
            codes = _process_relation_codes(relation, processes, definitions)
            if codes:
                problems[(relation.from_alias, relation.to_alias)] = codes
            continue
        source = definitions.get(relation.from_alias)
        target = definitions.get(relation.to_alias)
        codes = (
            ["target_without_primary_key"]
            if source is None or target is None
            else validate_relation(
                source, relation.from_fields, target, syncs.get(relation.to_alias)
            )
        )
        if codes:
            problems[(relation.from_alias, relation.to_alias)] = codes
    return problems


def row_rule_scopes(
    model: DataQaModel, matching: Sequence[RowRule]
) -> dict[str, dict[str, list[str | int]]]:
    """alias → source name → union of allowed values over the caller's matching rules."""
    scopes: dict[str, dict[str, list[str | int]]] = {}
    for rule in matching:
        alias, name = split_field(rule.field)
        values = scopes.setdefault(alias, {}).setdefault(name, [])
        values.extend(v for v in rule.values if v not in values)
    return scopes


SLUG = re.compile(r"[^a-z0-9_]")
