"""问数模型 content (frozen with the data_qa business version) and its deterministic helpers."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.relations import TargetSync, category, validate_relation

ALIAS = r"^[a-z][a-z0-9_]{0,29}$"
METRIC_KINDS = ("count", "count_distinct", "sum", "avg", "max", "min", "ratio")
GRAINS = ("day", "week", "month", "quarter", "year")
OPERATORS = ("eq", "ne", "lt", "lte", "gt", "gte", "in")


class Content(BaseModel):
    model_config = ConfigDict(
        extra="forbid", frozen=True, allow_inf_nan=False, str_strip_whitespace=True
    )


class ModelDataset(Content):
    alias: str = Field(pattern=ALIAS)
    dataset_id: UUID
    revision: int = Field(ge=1)


class ModelRelation(Content):
    from_alias: str = Field(pattern=ALIAS)
    from_fields: tuple[str, ...] = Field(min_length=1, max_length=4)
    to_alias: str = Field(pattern=ALIAS)


class MetricFilter(Content):
    field: str = Field(min_length=1, max_length=200)
    op: Literal["eq", "ne", "lt", "lte", "gt", "gte", "in"]
    value: str | int | float | bool | tuple[str | int | float, ...]


class ModelMetric(Content):
    name: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    label: str = Field(min_length=1, max_length=80)
    kind: Literal["count", "count_distinct", "sum", "avg", "max", "min", "ratio"]
    dataset: str = Field(pattern=ALIAS)
    field: str | None = Field(default=None, max_length=200)
    numerator: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,39}$")
    denominator: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,39}$")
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


class Example(Content):
    question: str = Field(min_length=1, max_length=300)
    negative: bool = False


class RowRuleSubject(Content):
    kind: Literal["person", "org_unit", "unit_leader"]
    id: UUID
    include_descendants: bool = True


class RowRule(Content):
    subject: RowRuleSubject
    field: str = Field(min_length=1, max_length=200)  # "<alias>.<source_name>"
    values: tuple[str | int, ...] = Field(min_length=1, max_length=500)


class DataQaModel(Content):
    datasets: tuple[ModelDataset, ...] = Field(min_length=1, max_length=20)
    relations: tuple[ModelRelation, ...] = Field(default=(), max_length=40)
    metrics: tuple[ModelMetric, ...] = Field(default=(), max_length=100)
    synonyms: tuple[Synonym, ...] = Field(default=(), max_length=200)
    examples: tuple[Example, ...] = Field(default=(), max_length=200)
    row_rules: tuple[RowRule, ...] = Field(default=(), max_length=200)

    @model_validator(mode="after")
    def _unique(self) -> DataQaModel:
        aliases = [d.alias for d in self.datasets]
        if len(set(aliases)) != len(aliases):
            raise ValueError("duplicate_alias")
        names = [m.name for m in self.metrics]
        if len(set(names)) != len(names):
            raise ValueError("duplicate_metric")
        return self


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


def relation_problems(
    model: DataQaModel,
    definitions: Mapping[str, DatasetDefinition],
    syncs: Mapping[str, TargetSync | None],
) -> dict[tuple[str, str], list[str]]:
    """Invalid relations by (from alias, to alias) with their reason codes (validate_relation)."""
    problems: dict[tuple[str, str], list[str]] = {}
    for relation in model.relations:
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
