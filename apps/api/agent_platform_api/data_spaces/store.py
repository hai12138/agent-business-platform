# ruff: noqa: E501
"""Data spaces, tables, records, history and proposals (platform_data_space.*).

Every record change writes the record and one history row in the same transaction. Queries are
built from validated field keys (`f<n>`) and bound parameters only."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg import sql
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.tenancy import view_ids

from .domain import (
    KEY,
    DataSpaceError,
    TableDefinition,
    TableField,
    TableQuery,
    coerce,
    identity_of,
)

S = "platform_data_space"
_SPACE = "id, tenant_id, name, description, created_by, created_at, updated_at, archived_at"
_TABLE = (
    "id, space_id, tenant_id, name, description, definition, revision, created_via, link,"
    " created_by, created_at, updated_at, archived_at"
)
_ROW = (
    "id, table_id, data, identity, version, state, created_by, created_at, updated_by, updated_at"
)
_PROPOSAL = (
    "id, tenant_id, space_id, table_id, kind, payload, state, owner_id, agent_id, conversation_id,"
    " turn_id, run_id, result, error_code, created_at, decided_at"
)
NUMERIC = ("integer", "decimal")


class DataSpaceStore:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    @contextmanager
    def _tx(self) -> Iterator[psycopg.Connection[dict[str, Any]]]:
        with psycopg.connect(self.dsn, row_factory=dict_row) as c:
            yield c

    # -- spaces -----------------------------------------------------------------------------
    def create_space(
        self, tenant: UUID, name: str, description: str, actor: UUID
    ) -> dict[str, Any]:
        with self._tx() as c:
            return c.execute(  # type: ignore[return-value]
                f"INSERT INTO {S}.spaces (id, tenant_id, name, description, created_by)"
                f" VALUES (%s,%s,%s,%s,%s) RETURNING {_SPACE}",
                (uuid4(), tenant, name, description, actor),
            ).fetchone()

    def spaces(self, *, include_archived: bool = False) -> list[dict[str, Any]]:
        with self._tx() as c:
            return c.execute(
                f"SELECT {_SPACE}, (SELECT count(*) FROM {S}.tables t WHERE t.space_id = s.id"
                " AND t.archived_at IS NULL) AS table_count"
                f" FROM {S}.spaces s WHERE (%s OR archived_at IS NULL)"
                " AND (%s::uuid[] IS NULL OR tenant_id = ANY(%s)) ORDER BY created_at, id",
                (include_archived, view_ids(), view_ids()),
            ).fetchall()

    def space(self, space_id: UUID) -> dict[str, Any]:
        with self._tx() as c:
            row = c.execute(
                f"SELECT {_SPACE} FROM {S}.spaces WHERE id = %s", (space_id,)
            ).fetchone()
        if row is None:
            raise DataSpaceError("data_space_not_found", 404)
        return row

    def spaces_by_id(self, ids: list[UUID]) -> dict[UUID, dict[str, Any]]:
        if not ids:
            return {}
        with self._tx() as c:
            rows = c.execute(
                f"SELECT {_SPACE} FROM {S}.spaces WHERE id = ANY(%s)", (ids,)
            ).fetchall()
        return {r["id"]: r for r in rows}

    def update_space(self, space_id: UUID, name: str, description: str) -> dict[str, Any]:
        with self._tx() as c:
            row = c.execute(
                f"UPDATE {S}.spaces SET name=%s, description=%s, updated_at=now()"
                f" WHERE id=%s AND archived_at IS NULL RETURNING {_SPACE}",
                (name, description, space_id),
            ).fetchone()
        if row is None:
            raise DataSpaceError("data_space_not_found", 404)
        return row

    def archive_space(self, space_id: UUID) -> dict[str, Any]:
        with self._tx() as c:
            row = c.execute(
                f"UPDATE {S}.spaces SET archived_at=now(), updated_at=now()"
                f" WHERE id=%s AND archived_at IS NULL RETURNING {_SPACE}",
                (space_id,),
            ).fetchone()
            if row is None:
                raise DataSpaceError("data_space_not_found", 404)
            c.execute(
                f"UPDATE {S}.tables SET archived_at=now(), updated_at=now()"
                " WHERE space_id=%s AND archived_at IS NULL",
                (space_id,),
            )
        return row

    # -- tables -----------------------------------------------------------------------------
    def create_table(
        self,
        space_id: UUID,
        name: str,
        description: str,
        definition: TableDefinition,
        actor: UUID,
        via: str,
        proposal_id: UUID | None = None,
        connection: psycopg.Connection[dict[str, Any]] | None = None,
        link: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        def run(c: psycopg.Connection[dict[str, Any]]) -> dict[str, Any]:
            space = c.execute(
                f"SELECT tenant_id FROM {S}.spaces WHERE id=%s AND archived_at IS NULL FOR SHARE",
                (space_id,),
            ).fetchone()
            if space is None:
                raise DataSpaceError("data_space_not_found", 404)
            try:
                row = c.execute(
                    f"INSERT INTO {S}.tables (id, space_id, tenant_id, name, description, definition,"
                    f" revision, created_via, link, created_by) VALUES (%s,%s,%s,%s,%s,%s,1,%s,%s,%s) RETURNING {_TABLE}",
                    (
                        uuid4(),
                        space_id,
                        space["tenant_id"],
                        name,
                        description,
                        Jsonb(definition.model_dump(mode="json")),
                        via,
                        Jsonb(link) if link is not None else None,
                        actor,
                    ),
                ).fetchone()
            except psycopg.errors.UniqueViolation:
                raise DataSpaceError("data_table_name_taken", 409, name) from None
            assert row is not None
            c.execute(
                f"INSERT INTO {S}.table_revisions (table_id, revision, definition, changed_by, proposal_id)"
                " VALUES (%s,1,%s,%s,%s)",
                (row["id"], Jsonb(definition.model_dump(mode="json")), actor, proposal_id),
            )
            return row

        if connection is not None:
            return run(connection)
        with self._tx() as c:
            return run(c)

    def tables(self, space_id: UUID) -> list[dict[str, Any]]:
        with self._tx() as c:
            return c.execute(
                f"SELECT {_TABLE}, (SELECT count(*) FROM {S}.rows r WHERE r.table_id = t.id"
                " AND r.state = 'active') AS row_count"
                f" FROM {S}.tables t WHERE space_id=%s AND archived_at IS NULL ORDER BY created_at, id",
                (space_id,),
            ).fetchall()

    def tables_in(self, space_ids: list[UUID]) -> list[dict[str, Any]]:
        if not space_ids:
            return []
        with self._tx() as c:
            return c.execute(
                f"SELECT {_TABLE} FROM {S}.tables t WHERE space_id = ANY(%s) AND archived_at IS NULL"
                " AND EXISTS (SELECT 1 FROM {S}.spaces s WHERE s.id = t.space_id AND s.archived_at IS NULL)"
                " ORDER BY created_at, id".replace("{S}", S),
                (space_ids,),
            ).fetchall()

    def table(self, table_id: UUID) -> dict[str, Any]:
        with self._tx() as c:
            row = c.execute(f"SELECT {_TABLE} FROM {S}.tables WHERE id=%s", (table_id,)).fetchone()
        if row is None:
            raise DataSpaceError("data_table_not_found", 404)
        return row

    def update_table(
        self,
        table_id: UUID,
        expected_revision: int,
        name: str,
        description: str,
        definition: TableDefinition,
        actor: UUID,
        proposal_id: UUID | None = None,
        connection: psycopg.Connection[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        def run(c: psycopg.Connection[dict[str, Any]]) -> dict[str, Any]:
            current = c.execute(
                f"SELECT {_TABLE} FROM {S}.tables WHERE id=%s AND archived_at IS NULL FOR UPDATE",
                (table_id,),
            ).fetchone()
            if current is None:
                raise DataSpaceError("data_table_not_found", 404)
            if current["revision"] != expected_revision:
                raise DataSpaceError("data_table_revision_conflict", 409)
            before = TableDefinition.model_validate(current["definition"])
            _require_compatible(before, definition)
            changed = definition != before
            try:
                row = c.execute(
                    f"UPDATE {S}.tables SET name=%s, description=%s, definition=%s, revision=revision+%s,"
                    f" updated_at=now() WHERE id=%s RETURNING {_TABLE}",
                    (
                        name,
                        description,
                        Jsonb(definition.model_dump(mode="json")),
                        1 if changed else 0,
                        table_id,
                    ),
                ).fetchone()
            except psycopg.errors.UniqueViolation:
                raise DataSpaceError("data_table_name_taken", 409, name) from None
            assert row is not None
            if changed:
                c.execute(
                    f"INSERT INTO {S}.table_revisions (table_id, revision, definition, changed_by, proposal_id)"
                    " VALUES (%s,%s,%s,%s,%s)",
                    (
                        table_id,
                        row["revision"],
                        Jsonb(definition.model_dump(mode="json")),
                        actor,
                        proposal_id,
                    ),
                )
                if before.identity != definition.identity:
                    _reindex(c, table_id, definition)
            return row

        if connection is not None:
            return run(connection)
        with self._tx() as c:
            return run(c)

    def table_revisions(self, table_id: UUID) -> list[dict[str, Any]]:
        with self._tx() as c:
            return c.execute(
                f"SELECT table_id, revision, definition, changed_by, changed_at, proposal_id"
                f" FROM {S}.table_revisions WHERE table_id=%s ORDER BY revision DESC",
                (table_id,),
            ).fetchall()

    def archive_table(self, table_id: UUID) -> dict[str, Any]:
        with self._tx() as c:
            row = c.execute(
                f"UPDATE {S}.tables SET archived_at=now(), updated_at=now()"
                f" WHERE id=%s AND archived_at IS NULL RETURNING {_TABLE}",
                (table_id,),
            ).fetchone()
        if row is None:
            raise DataSpaceError("data_table_not_found", 404)
        return row

    def set_link(self, table_id: UUID, link: dict[str, Any] | None) -> dict[str, Any]:
        with self._tx() as c:
            row = c.execute(
                f"UPDATE {S}.tables SET link=%s, updated_at=now() WHERE id=%s AND archived_at IS NULL"
                f" RETURNING {_TABLE}",
                (Jsonb(link) if link is not None else None, table_id),
            ).fetchone()
        if row is None:
            raise DataSpaceError("data_table_not_found", 404)
        return row

    # -- records ----------------------------------------------------------------------------
    def row(self, table_id: UUID, row_id: UUID) -> dict[str, Any]:
        with self._tx() as c:
            row = c.execute(
                f"SELECT {_ROW} FROM {S}.rows WHERE id=%s AND table_id=%s", (row_id, table_id)
            ).fetchone()
        if row is None:
            raise DataSpaceError("data_row_not_found", 404)
        return row

    def by_identity(self, table_id: UUID, identity: str) -> dict[str, Any] | None:
        with self._tx() as c:
            return c.execute(
                f"SELECT {_ROW} FROM {S}.rows WHERE table_id=%s AND identity=%s AND state='active'",
                (table_id, identity),
            ).fetchone()

    def insert_row(
        self,
        c: psycopg.Connection[dict[str, Any]],
        table_id: UUID,
        definition: TableDefinition,
        data: dict[str, Any],
        actor: UUID,
        via: str,
        proposal_id: UUID | None = None,
    ) -> dict[str, Any]:
        identity = identity_of(definition, data)
        try:
            with c.transaction():
                row = c.execute(
                    f"INSERT INTO {S}.rows (id, table_id, data, identity, version, state, created_by, updated_by)"
                    f" VALUES (%s,%s,%s,%s,1,'active',%s,%s) RETURNING {_ROW}",
                    (uuid4(), table_id, Jsonb(data), identity, actor, actor),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise DataSpaceError(
                "data_row_duplicate", 409, _identity_text(definition, data)
            ) from None
        assert row is not None
        _history(c, row, actor, via, proposal_id)
        return row

    def update_row(
        self,
        c: psycopg.Connection[dict[str, Any]],
        table_id: UUID,
        definition: TableDefinition,
        row_id: UUID,
        expected_version: int | None,
        changes: dict[str, Any] | None,
        state: str | None,
        actor: UUID,
        via: str,
        proposal_id: UUID | None = None,
    ) -> dict[str, Any]:
        current = c.execute(
            f"SELECT {_ROW} FROM {S}.rows WHERE id=%s AND table_id=%s FOR UPDATE",
            (row_id, table_id),
        ).fetchone()
        if current is None:
            raise DataSpaceError("data_row_not_found", 404)
        if expected_version is not None and current["version"] != expected_version:
            raise DataSpaceError("data_row_changed", 409)
        data = {**current["data"], **(changes or {})}
        new_state = state or current["state"]
        identity = identity_of(definition, data)
        try:
            with c.transaction():
                row = c.execute(
                    f"UPDATE {S}.rows SET data=%s, identity=%s, state=%s, version=version+1, updated_by=%s,"
                    f" updated_at=now() WHERE id=%s RETURNING {_ROW}",
                    (Jsonb(data), identity, new_state, actor, row_id),
                ).fetchone()
        except psycopg.errors.UniqueViolation:
            raise DataSpaceError(
                "data_row_duplicate", 409, _identity_text(definition, data)
            ) from None
        assert row is not None
        _history(c, row, actor, via, proposal_id)
        return row

    @contextmanager
    def transaction(self) -> Iterator[psycopg.Connection[dict[str, Any]]]:
        with self._tx() as c:
            yield c

    def history(self, table_id: UUID, row_id: UUID | None, limit: int) -> list[dict[str, Any]]:
        with self._tx() as c:
            return c.execute(
                "SELECT row_id, version, data, state, changed_by, changed_at, via, proposal_id"
                f" FROM {S}.row_history WHERE table_id=%s AND (%s::uuid IS NULL OR row_id=%s)"
                " ORDER BY changed_at DESC, version DESC LIMIT %s",
                (table_id, row_id, row_id, limit),
            ).fetchall()

    def all_rows(self, table_id: UUID) -> list[dict[str, Any]]:
        with self._tx() as c:
            return c.execute(
                f"SELECT {_ROW} FROM {S}.rows WHERE table_id=%s AND state='active' ORDER BY created_at, id",
                (table_id,),
            ).fetchall()

    # -- queries ----------------------------------------------------------------------------
    def query(
        self, table_id: UUID, definition: TableDefinition, spec: TableQuery
    ) -> dict[str, Any]:
        with self._tx() as c:
            return run_query(
                c, sql.Identifier(S, "rows"), sql.SQL("table_id = %s"), [table_id], definition, spec
            )

    def value_exists(self, table_id: UUID, key: str, value: str) -> bool:
        if not KEY.fullmatch(key):
            return False
        with self._tx() as c:
            row = c.execute(
                f"SELECT 1 FROM {S}.rows WHERE table_id=%s AND state='active'"
                " AND lower(btrim(data->>%s)) = lower(btrim(%s)) LIMIT 1",
                (table_id, key, value),
            ).fetchone()
        return row is not None

    def options(self, table_id: UUID, key: str, search: str, limit: int) -> list[str]:
        if not KEY.fullmatch(key):
            return []
        with self._tx() as c:
            rows = c.execute(
                f"SELECT DISTINCT data->>%s AS v FROM {S}.rows WHERE table_id=%s AND state='active'"
                " AND data->>%s IS NOT NULL AND (data->>%s) ILIKE %s ORDER BY v LIMIT %s",
                (
                    key,
                    table_id,
                    key,
                    key,
                    "%" + _escape_like(search) + "%",
                    limit,
                ),
            ).fetchall()
        return [str(r["v"]) for r in rows]

    def referenced_by_business(self, table_id: UUID) -> bool:
        """Whether a business revision or version declares a field reference to this table."""
        needle = '"table_id": "' + str(table_id) + '"'
        with self._tx() as c:
            present = c.execute("SELECT to_regclass('platform_business.revisions') AS r").fetchone()
            if not present or present["r"] is None:
                return False
            row = c.execute(
                "SELECT 1 WHERE EXISTS (SELECT 1 FROM platform_business.revisions"
                " WHERE strpos(blueprint::text, %s) > 0) OR EXISTS (SELECT 1 FROM"
                " platform_business.versions WHERE strpos(snapshot::text, %s) > 0)",
                (needle, needle),
            ).fetchone()
        return row is not None

    # -- proposals --------------------------------------------------------------------------
    def add_proposal(self, values: dict[str, Any]) -> dict[str, Any]:
        with self._tx() as c:
            return c.execute(  # type: ignore[return-value]
                f"INSERT INTO {S}.proposals (id, tenant_id, space_id, table_id, kind, payload, state, owner_id,"
                " agent_id, conversation_id, turn_id, run_id) VALUES"
                f" (%s,%s,%s,%s,%s,%s,'proposed',%s,%s,%s,%s,%s) RETURNING {_PROPOSAL}",
                (
                    uuid4(),
                    values["tenant_id"],
                    values["space_id"],
                    values.get("table_id"),
                    values["kind"],
                    Jsonb(values["payload"]),
                    values["owner_id"],
                    values["agent_id"],
                    values["conversation_id"],
                    values["turn_id"],
                    values["run_id"],
                ),
            ).fetchone()

    def proposal(self, proposal_id: UUID) -> dict[str, Any] | None:
        with self._tx() as c:
            return c.execute(
                f"SELECT {_PROPOSAL} FROM {S}.proposals WHERE id=%s", (proposal_id,)
            ).fetchone()

    def lock_proposal(
        self, c: psycopg.Connection[dict[str, Any]], proposal_id: UUID
    ) -> dict[str, Any] | None:
        return c.execute(
            f"SELECT {_PROPOSAL} FROM {S}.proposals WHERE id=%s FOR UPDATE", (proposal_id,)
        ).fetchone()

    def decide(
        self,
        c: psycopg.Connection[dict[str, Any]],
        proposal_id: UUID,
        state: str,
        result: dict[str, Any] | None,
        code: str | None,
    ) -> dict[str, Any]:
        return c.execute(  # type: ignore[return-value]
            f"UPDATE {S}.proposals SET state=%s, result=%s, error_code=%s, decided_at=now()"
            f" WHERE id=%s RETURNING {_PROPOSAL}",
            (state, Jsonb(result) if result is not None else None, code, proposal_id),
        ).fetchone()

    def open_proposals(self, conversation_id: UUID, owner_id: UUID) -> list[dict[str, Any]]:
        with self._tx() as c:
            return c.execute(
                f"SELECT {_PROPOSAL} FROM {S}.proposals WHERE conversation_id=%s AND owner_id=%s"
                " AND state='proposed' ORDER BY created_at",
                (conversation_id, owner_id),
            ).fetchall()

    def conversation(self, conversation_id: UUID) -> dict[str, Any] | None:
        with self._tx() as c:
            return c.execute(
                "SELECT owner_id, agent_id, mode FROM platform_conversation.heads WHERE id=%s",
                (conversation_id,),
            ).fetchone()


def _identity_text(definition: TableDefinition, data: dict[str, Any]) -> str:
    labels = {f.key: f.label for f in definition.fields}
    return "、".join(f"{labels[k]}={data.get(k)}" for k in definition.identity)


def _history(
    c: psycopg.Connection[dict[str, Any]],
    row: dict[str, Any],
    actor: UUID,
    via: str,
    proposal: UUID | None,
) -> None:
    c.execute(
        f"INSERT INTO {S}.row_history (row_id, version, table_id, data, state, changed_by, via, proposal_id)"
        " VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        (
            row["id"],
            row["version"],
            row["table_id"],
            Jsonb(row["data"]),
            row["state"],
            actor,
            via,
            proposal,
        ),
    )


def _require_compatible(before: TableDefinition, after: TableDefinition) -> None:
    """Fields are never removed or retyped; they may be renamed, described or deactivated."""
    now = {f.key: f for f in after.fields}
    for field in before.fields:
        changed = now.get(field.key)
        if changed is None:
            raise DataSpaceError("field_removal_forbidden", 422, field.label)
        if changed.type != field.type:
            raise DataSpaceError("field_type_change_forbidden", 422, field.label)


def _reindex(
    c: psycopg.Connection[dict[str, Any]], table_id: UUID, definition: TableDefinition
) -> None:
    rows = c.execute(
        f"SELECT id, data FROM {S}.rows WHERE table_id=%s AND state='active'", (table_id,)
    ).fetchall()
    seen: dict[str, UUID] = {}
    for row in rows:
        identity = identity_of(definition, row["data"])
        if identity is not None and identity in seen:
            raise DataSpaceError(
                "identity_has_duplicates", 409, _identity_text(definition, row["data"])
            )
        if identity is not None:
            seen[identity] = row["id"]
    c.execute(f"UPDATE {S}.rows SET identity=NULL WHERE table_id=%s", (table_id,))
    for row in rows:
        c.execute(
            f"UPDATE {S}.rows SET identity=%s WHERE id=%s",
            (identity_of(definition, row["data"]), row["id"]),
        )


def _expr(field: TableField) -> sql.Composable:
    if not KEY.fullmatch(field.key):
        raise DataSpaceError("field_unknown", 422)
    text = sql.SQL("(data->>{})").format(sql.Literal(field.key))
    if field.type in NUMERIC:
        return sql.SQL("(data->>{})::numeric").format(sql.Literal(field.key))
    if field.type == "boolean":
        return sql.SQL("(data->>{})::boolean").format(sql.Literal(field.key))
    return text


def _escape_like(text: str) -> str:
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def _bound(field: TableField, value: Any, op: str) -> Any:
    if field.type == "datetime" and isinstance(value, str) and len(value.strip()) == 10:
        day = coerce(TableField(key=field.key, label=field.label, type="date"), value)
        start = coerce(field, day + "T00:00:00")
        if op in ("lte", "gt"):
            moment = datetime.fromisoformat(start.replace("Z", "+00:00")) + timedelta(
                days=1, seconds=-1
            )
            return moment.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        return start
    if field.type == "enum" and op in ("contains", "ne", "eq"):
        return str(value).strip()
    return coerce(field, value)


def _where(definition: TableDefinition, spec: TableQuery) -> tuple[sql.Composable, list[Any]]:
    parts: list[sql.Composable] = []
    params: list[Any] = []
    if not spec.include_inactive:
        parts.append(sql.SQL("state = 'active'"))
    for item in spec.filters:
        field = definition.by_label(item.field)
        expr = _expr(field)
        raw = sql.SQL("(data->>{})").format(sql.Literal(field.key))
        if item.op == "empty":
            parts.append(raw + sql.SQL(" IS NULL"))
            continue
        if item.op == "not_empty":
            parts.append(raw + sql.SQL(" IS NOT NULL"))
            continue
        if item.op == "contains":
            parts.append(raw + sql.SQL(" ILIKE %s"))
            params.append("%" + _escape_like(str(item.value or "").strip()) + "%")
            continue
        if item.op == "in":
            values = item.value if isinstance(item.value, list) else [item.value]
            if not values or len(values) > 50:
                raise DataSpaceError("filter_value_invalid", 422, field.label)
            coerced = [_bound(field, v, "eq") for v in values]
            if field.type == "text":
                parts.append(sql.SQL("lower(") + expr + sql.SQL(") = ANY(%s)"))
                params.append([str(v).lower() for v in coerced])
            else:
                parts.append(expr + sql.SQL(" = ANY(%s)"))
                params.append(coerced)
            continue
        if item.value is None:
            raise DataSpaceError("filter_value_invalid", 422, field.label)
        value = _bound(field, item.value, item.op)
        symbol = {"eq": "=", "ne": "<>", "gt": ">", "gte": ">=", "lt": "<", "lte": "<="}[item.op]
        if field.type == "text" and item.op in ("eq", "ne"):
            parts.append(sql.SQL("lower(") + expr + sql.SQL(") " + symbol + " lower(%s)"))
        else:
            parts.append(expr + sql.SQL(" " + symbol + " %s"))
        params.append(value)
    if spec.search:
        parts.append(
            sql.SQL("EXISTS (SELECT 1 FROM jsonb_each_text(data) e WHERE e.value ILIKE %s)")
        )
        params.append("%" + _escape_like(spec.search.strip()) + "%")
    if not parts:
        return sql.SQL("TRUE"), params
    return sql.SQL(" AND ").join(parts), params


def _order(definition: TableDefinition, spec: TableQuery) -> sql.Composable:
    items: list[sql.Composable] = []
    for item in spec.sort:
        field = definition.by_label(item.field)
        items.append(_expr(field) + sql.SQL(" DESC NULLS LAST" if item.desc else " ASC NULLS LAST"))
    items.append(sql.SQL("created_at, id"))
    return sql.SQL(", ").join(items)


def run_query(
    c: psycopg.Connection[dict[str, Any]],
    source: sql.Composable,
    base: sql.Composable,
    base_params: list[Any],
    definition: TableDefinition,
    spec: TableQuery,
) -> dict[str, Any]:
    """Rows (with the total) or grouped figures over `source`, a relation with the record
    columns (`data` JSON keyed by field key, `state`, `created_at`, `id`)."""
    where, params = _where(definition, spec)
    head = sql.SQL(" FROM {} WHERE ").format(source) + base + sql.SQL(" AND ") + where
    if spec.metrics:
        return _aggregate(c, head, definition, spec, [*base_params, *params])
    total = c.execute(sql.SQL("SELECT count(*) AS n") + head, (*base_params, *params)).fetchone()
    rows = c.execute(
        sql.SQL("SELECT " + _ROW)
        + head
        + sql.SQL(" ORDER BY ")
        + _order(definition, spec)
        + sql.SQL(" LIMIT %s OFFSET %s"),
        (*base_params, *params, spec.limit, spec.offset),
    ).fetchall()
    return {"total": int(total["n"]) if total else 0, "rows": rows}


def _aggregate(
    c: psycopg.Connection[dict[str, Any]],
    head: sql.Composable,
    definition: TableDefinition,
    spec: TableQuery,
    params: list[Any],
) -> dict[str, Any]:
    groups = [definition.by_label(label) for label in spec.group_by]
    selects: list[sql.Composable] = [
        sql.SQL("(data->>{}) AS {}").format(sql.Literal(g.key), sql.Identifier("g" + str(i)))
        for i, g in enumerate(groups)
    ]
    for i, metric in enumerate(spec.metrics):
        alias = sql.Identifier("m" + str(i))
        if metric.fn == "count":
            selects.append(sql.SQL("count(*) AS {}").format(alias))
            continue
        if metric.field is None:
            raise DataSpaceError("metric_field_required", 422)
        field = definition.by_label(metric.field)
        if metric.fn in ("sum", "avg") and field.type not in NUMERIC:
            raise DataSpaceError("metric_field_not_numeric", 422, field.label)
        selects.append(
            sql.SQL("{}(").format(sql.SQL(metric.fn))
            + _expr(field)
            + sql.SQL(") AS {}").format(alias)
        )
    query = sql.SQL("SELECT ") + sql.SQL(", ").join(selects) + head
    if groups:
        query += (
            sql.SQL(" GROUP BY ")
            + sql.SQL(", ").join(sql.Identifier("g" + str(i)) for i in range(len(groups)))
            + sql.SQL(" ORDER BY m0 DESC NULLS LAST LIMIT %s")
        )
        rows = c.execute(query, (*params, min(spec.limit, 200))).fetchall()
    else:
        rows = c.execute(query, tuple(params)).fetchall()
    return {"groups": groups, "aggregates": rows}
