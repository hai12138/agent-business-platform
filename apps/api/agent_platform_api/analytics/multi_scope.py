"""Row-scope injection for multi-table MetricFlow SQL.

Every allowed base-table reference becomes a scoped subquery; a table's scope is its own structured
filter plus, transitively, the scope of every table it references along the relation graph
(`fk IN (SELECT pk FROM <referenced, scoped>)`). MetricFlow joins from the fact side with LEFT
JOIN, so a scope on a dimension alone would leave out-of-scope fact rows in NULL groups; pushing
the scope down removes them. Predicates are structured (column, operator, typed value) and built
as sqlglot expressions — no caller string reaches the SQL text."""

from __future__ import annotations

import logging
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

import sqlglot
from sqlglot import exp

logger = logging.getLogger(__name__)
Operator = Literal["eq", "ne", "lt", "lte", "gt", "gte", "in", "is_null", "not_null"]
_COMPARE: dict[str, type[exp.Expression]] = {
    "eq": exp.EQ, "ne": exp.NEQ, "lt": exp.LT, "lte": exp.LTE, "gt": exp.GT, "gte": exp.GTE,
}  # fmt: skip


class ScopeError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class Condition:
    column: str
    op: Operator
    value: Any = None


@dataclass(frozen=True)
class Scope:
    all_of: tuple[Condition, ...] = ()


@dataclass(frozen=True)
class Relation:
    """`from_table.from_columns` references `to_table.to_columns` (many-to-one)."""

    from_table: str
    from_columns: tuple[str, ...]
    to_table: str
    to_columns: tuple[str, ...]


def _literal(value: Any) -> exp.Expression:
    if isinstance(value, bool):
        return exp.Boolean(this=value)
    if isinstance(value, int | Decimal | float):
        return exp.Literal.number(str(value))
    if isinstance(value, datetime):
        return exp.Cast(
            this=exp.Literal.string(value.isoformat()), to=exp.DataType.build("timestamptz")
        )
    if isinstance(value, date):
        return exp.Cast(this=exp.Literal.string(value.isoformat()), to=exp.DataType.build("date"))
    if isinstance(value, str):
        return exp.Literal.string(value)
    raise ScopeError("scope_value_invalid")


def _identifier(name: str) -> exp.Column:
    if not isinstance(name, str) or not name:
        raise ScopeError("scope_column_invalid")
    return exp.column(name, quoted=True)


def condition_expression(condition: Condition) -> exp.Expression:
    column = _identifier(condition.column)
    if condition.op in _COMPARE:
        return _COMPARE[condition.op](this=column, expression=_literal(condition.value))
    if condition.op == "in":
        values = condition.value
        if not isinstance(values, list | tuple) or not values or len(values) > 1000:
            raise ScopeError("scope_value_invalid")
        return exp.In(this=column, expressions=[_literal(v) for v in values])
    if condition.op == "is_null":
        return exp.Is(this=column, expression=exp.Null())
    if condition.op == "not_null":
        return exp.Not(this=exp.Is(this=column, expression=exp.Null()))
    raise ScopeError("scope_operator_invalid")


class ScopeInjector:
    def __init__(
        self,
        schema: str,
        allowed: Collection[str],
        scopes: Mapping[str, Scope],
        relations: Sequence[Relation] = (),
        allowed_functions: Collection[str] = (),
        sources: Mapping[str, exp.Select] | None = None,
    ) -> None:
        # `sources` maps an allowed table to the platform-built SELECT that stands for it
        # (source pushdown: the flattened relations as inline subqueries, no object in the source)
        self.sources = dict(sources or {})
        self.schema, self.allowed = schema, frozenset(allowed)
        self.scopes, self.relations = dict(scopes), tuple(relations)
        self.functions = frozenset(f.lower() for f in allowed_functions)
        for name in self.scopes:
            if name not in self.allowed:
                raise ScopeError("scope_table_not_allowed")

    # -- predicates ---------------------------------------------------------------------------
    def _table(self, name: str) -> exp.Table:
        return exp.Table(
            this=exp.to_identifier(name, quoted=True),
            db=exp.to_identifier(self.schema, quoted=True),
        )

    def effective(self, table: str, stack: tuple[str, ...] = ()) -> exp.Expression | None:
        """Own scope AND, per referenced table with an effective scope, the key push-down."""
        if table in stack:
            raise ScopeError("relation_cycle")
        parts: list[exp.Expression] = [
            condition_expression(c) for c in self.scopes.get(table, Scope()).all_of
        ]
        for relation in self.relations:
            if relation.from_table != table:
                continue
            if relation.to_table not in self.allowed:
                raise ScopeError("relation_table_not_allowed")
            inner = self.effective(relation.to_table, (*stack, table))
            if inner is None:
                continue
            query = (
                exp.select(*[_identifier(c) for c in relation.to_columns])
                .from_(self._table(relation.to_table))
                .where(inner)
            )
            left: exp.Expression = (
                _identifier(relation.from_columns[0])
                if len(relation.from_columns) == 1
                else exp.Tuple(expressions=[_identifier(c) for c in relation.from_columns])
            )
            parts.append(exp.In(this=left, query=query.subquery()))
        if not parts:
            return None
        combined = parts[0]
        for part in parts[1:]:
            combined = exp.And(this=combined, expression=part)
        return combined

    # -- rewrite ------------------------------------------------------------------------------
    def rewrite(self, compiled: str) -> str:
        try:
            statements = sqlglot.parse(compiled, read="postgres")
        except sqlglot.errors.SqlglotError:
            raise ScopeError("query_invalid") from None
        if len(statements) != 1 or not isinstance(statements[0], exp.Select | exp.With):
            raise ScopeError("query_invalid")
        tree = statements[0]
        if tree.find(
            exp.Insert, exp.Update, exp.Delete, exp.Create, exp.Drop, exp.Command, exp.Set
        ):
            raise ScopeError("query_invalid")
        for function in tree.find_all(exp.Anonymous):
            if str(function.name).lower() not in self.functions:
                raise ScopeError("query_invalid")
        ctes = {cte.alias for cte in tree.find_all(exp.CTE)}
        for table in list(tree.find_all(exp.Table)):
            schema = table.args.get("db")
            if schema is None and table.args.get("catalog") is None and table.name in ctes:
                continue
            if table.name not in self.allowed or schema is None or schema.name != self.schema:
                raise ScopeError("query_invalid")
            predicate = self.effective(table.name)
            alias = table.alias or table.name
            origin: exp.Expression = (
                self.sources[table.name].subquery(table.name)
                if table.name in self.sources
                else self._table(table.name)
            )
            if predicate is not None:
                table.replace(exp.select("*").from_(origin).where(predicate).subquery(alias))
            elif table.name in self.sources:
                table.replace(exp.select("*").from_(origin).subquery(alias))
        return tree.sql(dialect="postgres")


class ScopeGuard:
    """Refuses a result whose group-by column is NULL although the source column is NOT NULL.

    Such a NULL group can only come from a join that lost its dimension row — an out-of-scope
    leak or a broken relation — so the whole result is refused (codes only are logged)."""

    def __init__(self, not_null: Collection[str]) -> None:
        self.not_null = frozenset(not_null)

    @classmethod
    def from_nullable(cls, columns: Mapping[str, bool]) -> ScopeGuard:
        """`columns` maps an output column to its `nullable` flag from the dataset field."""
        return cls([name for name, nullable in columns.items() if not nullable])

    def check(self, columns: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
        for index, name in enumerate(columns):
            if name in self.not_null and any(row[index] is None for row in rows):
                logger.warning("scope_violation column=%s", name)
                raise ScopeError("scope_violation")
