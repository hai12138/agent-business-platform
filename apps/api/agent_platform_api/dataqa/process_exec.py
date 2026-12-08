"""Process aliases in a 问数 query: no static views. A platform-built flattened SELECT stands in for
the flat view `vf_<alias>` (the `sources` mechanism of `ScopeInjector`), joining the caller-scoped
process subquery with the stored datasets of the model."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import sqlglot
from sqlglot import exp

from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.storage import TableInfo

from .domain import DataQaModel, ProcessSource, process_column_types, process_key
from .engine import DatasetFacts, QaError, descendants, vcol

# identifiers are keys, not dimensions to group by
_ID_COLUMNS = frozenset({"instance_id", "applicant_id", "task_id", "node_id", "handler_id"})


def process_definition(source: ProcessSource) -> DatasetDefinition:
    types = process_column_types(source)
    labels = {f.column: (f.label, f.classification) for f in source.fields}
    return DatasetDefinition.model_validate(
        {
            "fields": [
                {
                    "source_name": name,
                    "label": labels.get(name, (name, "Internal"))[0],
                    "type": kind,
                    "classification": labels.get(name, (name, "Internal"))[1],
                    "role": "dimension"
                    if kind in ("text", "enum", "boolean") and name not in _ID_COLUMNS
                    else "none",
                }
                for name, kind in types.items()
            ],
            "primary_key": [process_key(source)],
        }
    )


def process_facts(source: ProcessSource) -> DatasetFacts:
    """Virtual facts of a process alias: the "table" is the scoped subquery named `p_<alias>`."""
    columns = {
        name: {"column": name, "type": kind, "active": True}
        for name, kind in process_column_types(source).items()
    }
    return DatasetFacts(
        source.alias, process_definition(source), TableInfo("", "p_" + source.alias, 0, columns)
    )


def kinds_for(alias: str, model: DataQaModel, facts: Mapping[str, DatasetFacts]) -> dict[str, str]:
    """column -> kind of the flattened view of `alias`, process members included (they are not
    in the static views, so the kinds come from the facts)."""
    kinds: dict[str, str] = {}
    for member in [alias, *descendants(model)[alias]]:
        item = facts[member]
        for field in item.definition.fields:
            entry = item.table.columns.get(field.source_name)
            if entry is not None and entry.get("active", True):
                kinds[vcol(member, field.source_name)] = field.type
    kinds[alias + "_loadedat"] = "datetime"
    return kinds


def flatten_analytics_select(
    alias: str,
    model: DataQaModel,
    facts: Mapping[str, DatasetFacts],
    process_sql: Mapping[str, str],
) -> exp.Select:
    """The flattened relations of `alias` as one SELECT: process members come from their scoped
    subquery, stored datasets from their `ext_` table (soft-deleted rows excluded)."""
    below = descendants(model)[alias]
    members = [alias, *below]
    parents: dict[str, str] = {}
    for member in below:
        parent = next(
            (
                r.from_alias
                for r in model.relations
                if r.to_alias == member and (r.from_alias == alias or r.from_alias in below)
            ),
            None,
        )
        if parent is None:
            raise QaError("relation_ambiguous", "引用关系不连通")
        parents[member] = parent

    def source(member: str) -> exp.Expression:
        if member in process_sql:
            parsed = sqlglot.parse_one(process_sql[member], read="postgres")
            assert isinstance(parsed, exp.Select)
            return parsed.subquery(member)
        info = facts[member].table
        return exp.Table(
            this=exp.to_identifier(info.table, quoted=True),
            db=exp.to_identifier(info.schema, quoted=True),
            alias=exp.TableAlias(this=exp.to_identifier(member, quoted=True)),
        )

    def physical(member: str, name: str) -> str:
        return str(facts[member].table.columns[name]["column"])

    columns: list[Any] = []
    for member in members:
        for field in facts[member].definition.fields:
            entry = facts[member].table.columns.get(field.source_name)
            if entry is None or not entry.get("active", True):
                continue
            columns.append(
                exp.alias_(
                    exp.column(physical(member, field.source_name), table=member, quoted=True),
                    vcol(member, field.source_name),
                    quoted=True,
                )
            )
    loaded = (
        exp.Cast(this=exp.Null(), to=exp.DataType.build("timestamptz"))
        if alias in process_sql
        else exp.column("_synced_at", table=alias, quoted=True)
    )
    columns.append(exp.alias_(loaded, alias + "_loadedat", quoted=True))
    select = exp.select(*columns).from_(source(alias))
    if alias not in process_sql:
        select = select.where(
            exp.Is(this=exp.column("_deleted_at", table=alias, quoted=True), expression=exp.Null())
        )
    relation_of = {(r.from_alias, r.to_alias): r for r in model.relations}
    for member in below:
        relation = relation_of[(parents[member], member)]
        target_key = (
            [process_key(_process(model, member))]
            if member in process_sql
            else list(facts[member].definition.primary_key)
        )
        condition: exp.Expression | None = None
        for from_field, key in zip(relation.from_fields, target_key, strict=True):
            target: exp.Expression = exp.column(physical(member, key), table=member, quoted=True)
            if member in process_sql:
                # dataset fields referencing a process carry the instance id as text
                target = exp.Cast(this=target, to=exp.DataType.build("text"))
            part = exp.EQ(
                this=exp.column(
                    physical(parents[member], from_field), table=parents[member], quoted=True
                ),
                expression=target,
            )
            condition = part if condition is None else exp.And(this=condition, expression=part)
        assert condition is not None
        if member not in process_sql:
            condition = exp.And(
                this=condition,
                expression=exp.Is(
                    this=exp.column("_deleted_at", table=member, quoted=True), expression=exp.Null()
                ),
            )
        select = select.join(source(member), on=condition, join_type="left")
    return select


def _process(model: DataQaModel, alias: str) -> ProcessSource:
    return next(p for p in model.processes if p.alias == alias)
