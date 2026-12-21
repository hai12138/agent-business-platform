# ruff: noqa: E501
"""Console management of data spaces and the proposal lifecycle shared by the card and WeChat.

Console actions use the platform `dataset` management permissions (read / create / update).
A proposal is made by the agent for the conversation owner; only that owner confirms or declines
it, and confirmation re-validates everything against the current table."""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.analytics.isolation import run_in_clean_thread
from agent_platform_api.authorization.tenancy import creation_tenant, view_filter

from .domain import (
    QUERY_LIMIT,
    TYPE_TEXT,
    DataSpaceError,
    FieldInput,
    TableDefinition,
    TableField,
    TableQuery,
    _reason,
    check_required,
    coerce,
    definition_from,
    display,
    identity_of,
    labelled,
    normalize_values,
    with_fields,
)
from .store import DataSpaceStore

logger = logging.getLogger(__name__)
ERROR_TEXT = {
    "data_space_not_found": "资料库不存在或已归档",
    "data_table_not_found": "数据表不存在或已归档",
    "data_table_name_taken": "同一资料库中已有同名数据表",
    "data_table_revision_conflict": "数据表已被修改，请刷新后重试",
    "data_row_not_found": "记录不存在",
    "data_row_changed": "记录已被他人修改，请重新查询后再提出",
    "data_row_duplicate": "已有相同唯一标识的记录",
    "value_invalid": "字段取值不符合类型",
    "value_required": "必填字段没有填写",
    "field_unknown": "没有这个字段",
    "field_removal_forbidden": "字段不能删除，只能停用",
    "field_type_change_forbidden": "字段类型不能修改",
    "identity_has_duplicates": "现有记录中唯一标识有重复，不能设为唯一标识",
    "identity_field_invalid": "唯一标识字段无效",
    "duplicate_field_label": "字段名称重复",
    "enum_values_required": "枚举字段需要填写可选值",
    "enum_values_invalid": "枚举可选值重复或为空",
    "table_definition_invalid": "数据表字段定义无效",
    "proposal_not_found": "提议不存在",
    "proposal_decided": "提议已处理",
    "proposal_owner_only": "只有提出人本人可以确认",
    "filter_value_invalid": "筛选条件取值无效",
    "metric_field_not_numeric": "求和与平均只能用于数字字段",
    "external_write_failed": "写入外部数据源失败",
    "external_write_unknown": "写入外部数据源的结果未知，请到数据源核对",
    "external_write_disabled": "该数据表关联的数据源没有开启写入",
    "import_empty": "文件中没有数据",
    "linked_table_console_write": "关联外部数据源的表在数据源中维护，不能在这里直接修改",
    "linked_dataset_not_synced": "只能关联已同步（落库）的数据集，请先完成同步",
    "linked_dataset_unconfirmed": "数据集还没有已确认的修订",
    "linked_dataset_no_fields": "数据集没有可用字段（敏感与受限字段不会关联）",
    "linked_storage_unavailable": "分析库未配置，不能关联数据集",
    "linked_write_requires_primary_key": "写入需要数据集设置主键",
    "linked_write_unsupported": "这种数据集不支持写入",
    "linked_write_method_invalid": "写入接口的请求方式无效",
    "linked_write_path_invalid": "写入接口的路径无效",
    "linked_table_required": "这张表没有关联外部数据源",
    "external_deactivate_unsupported": "外部数据源的记录不能在对话中停用",
    "external_row_mismatch": "更新没有恰好影响一行，已回滚",
    "external_row_key_missing": "记录缺少主键，不能写回数据源",
    "external_write_unavailable": "数据源运行未配置，不能写入",
}


def error_text(code: str, detail: str = "") -> str:
    base = ERROR_TEXT.get(code, code)
    return base + ("：" + detail if detail else "")


def field_view(field: TableField) -> dict[str, Any]:
    return {
        "key": field.key,
        "label": field.label,
        "type": field.type,
        "type_text": TYPE_TEXT[field.type],
        "enum_values": list(field.enum_values),
        "required": field.required,
        "description": field.description,
        "active": field.active,
    }


def table_view(row: dict[str, Any], **extra: Any) -> dict[str, Any]:
    definition = TableDefinition.model_validate(row["definition"])
    labels = {f.key: f.label for f in definition.fields}
    return {
        "id": str(row["id"]),
        "space_id": str(row["space_id"]),
        "name": row["name"],
        "description": row["description"],
        "revision": row["revision"],
        "created_via": row["created_via"],
        "fields": [field_view(f) for f in definition.fields],
        "identity": [labels[k] for k in definition.identity],
        "identity_keys": list(definition.identity),
        "link": row.get("link"),
        "archived": row["archived_at"] is not None,
        "updated_at": row["updated_at"].isoformat(),
        **({"row_count": int(row["row_count"])} if "row_count" in row else {}),
        **extra,
    }


def space_view(row: dict[str, Any], **extra: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "tenant_id": str(row["tenant_id"]),
        "name": row["name"],
        "description": row["description"],
        "archived": row["archived_at"] is not None,
        "created_at": row["created_at"].isoformat(),
        "updated_at": row["updated_at"].isoformat(),
        **({"table_count": int(row["table_count"])} if "table_count" in row else {}),
        **extra,
    }


def row_view(definition: TableDefinition, row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "version": row["version"],
        "state": row["state"],
        "values": {f.key: display(f, row["data"].get(f.key)) for f in definition.fields},
        "updated_at": row["updated_at"].isoformat(),
        "updated_by": str(row["updated_by"]),
    }


class DataSpaceService:
    def __init__(
        self,
        store: DataSpaceStore,
        authority: Any = None,
        external: Any = None,
        on_change: Callable[[UUID], None] | None = None,
    ) -> None:
        self.store, self.authority, self._external = store, authority, external
        self.on_change = on_change

    @property
    def external(self) -> Any:
        """The linked-table port; a zero-argument callable is resolved at use (late wiring)."""
        found = self._external
        return found() if callable(found) and not hasattr(found, "apply") else found

    # -- authority --------------------------------------------------------------------------
    def _require(self, action: str) -> None:
        if self.authority is None:
            raise DataSpaceError("data_space_unavailable", 503)
        self.authority.require(action, "dataset", None)

    def _visible(self, tenant: UUID) -> None:
        allowed = view_filter()
        if allowed is not None and tenant not in allowed:
            raise DataSpaceError("data_space_not_found", 404)

    def _space(self, space_id: UUID) -> dict[str, Any]:
        space = self.store.space(space_id)
        self._visible(space["tenant_id"])
        return space

    def _table(self, table_id: UUID) -> dict[str, Any]:
        table = self.store.table(table_id)
        self._visible(table["tenant_id"])
        return table

    def _changed(self, table_id: UUID) -> None:
        if self.on_change is not None:
            try:
                self.on_change(table_id)
            except Exception:  # noqa: BLE001 - a refresh failure never undoes a committed change
                logger.warning("data table change hook failed for %s", table_id)

    # -- spaces -----------------------------------------------------------------------------
    def spaces(self) -> list[dict[str, Any]]:
        self._require("read")
        return [space_view(r) for r in self.store.spaces()]

    def create_space(
        self, name: str, description: str, actor: UUID, tenant: UUID | None = None
    ) -> dict[str, Any]:
        self._require("create")
        return space_view(
            self.store.create_space(creation_tenant(tenant), name.strip(), description, actor)
        )

    def space(self, space_id: UUID) -> dict[str, Any]:
        self._require("read")
        space = self._space(space_id)
        return space_view(space, tables=[table_view(t) for t in self.store.tables(space_id)])

    def update_space(self, space_id: UUID, name: str, description: str) -> dict[str, Any]:
        self._require("update")
        self._space(space_id)
        return space_view(self.store.update_space(space_id, name.strip(), description))

    def archive_space(self, space_id: UUID) -> dict[str, Any]:
        self._require("update")
        self._space(space_id)
        return space_view(self.store.archive_space(space_id))

    # -- tables -----------------------------------------------------------------------------
    def create_table(
        self,
        space_id: UUID,
        name: str,
        description: str,
        fields: list[FieldInput],
        identity: list[str],
        actor: UUID,
    ) -> dict[str, Any]:
        self._require("create")
        self._space(space_id)
        definition = definition_from(fields, identity)
        table = self.store.create_table(
            space_id, name.strip(), description, definition, actor, "console"
        )
        self._changed(table["id"])
        return table_view(table)

    def table(self, table_id: UUID) -> dict[str, Any]:
        self._require("read")
        table = self._table(table_id)
        return table_view(
            table,
            revisions=[
                {
                    "revision": r["revision"],
                    "changed_at": r["changed_at"].isoformat(),
                    "changed_by": str(r["changed_by"]),
                    "via": "conversation" if r["proposal_id"] else "console",
                }
                for r in self.store.table_revisions(table_id)
            ],
        )

    def update_table(
        self,
        table_id: UUID,
        expected_revision: int,
        name: str,
        description: str,
        fields: list[dict[str, Any]],
        identity: list[str],
        actor: UUID,
    ) -> dict[str, Any]:
        """`fields`: existing fields by key (label/description/required/enum_values/active may
        change) followed by new fields without a key."""
        self._require("update")
        table = self._table(table_id)
        current = TableDefinition.model_validate(table["definition"])
        built: list[TableField] = []
        known = {f.key: f for f in current.fields}
        for item in fields:
            key = item.get("key")
            payload = {
                k: v
                for k, v in item.items()
                if k in ("label", "type", "enum_values", "required", "description", "active")
            }
            try:
                if key:
                    if key not in known:
                        raise DataSpaceError("field_unknown", 422, str(key))
                    merged = known[key].model_dump() | {
                        k: v for k, v in payload.items() if k != "type"
                    }
                    built.append(TableField.model_validate(merged))
                else:
                    probe = TableDefinition.model_construct(fields=tuple([*current.fields, *built]))
                    built.append(TableField(key=probe.next_key(), **payload))
            except ValueError as error:
                raise DataSpaceError(_reason(error), 422) from None
        missing = [f for f in current.fields if f.key not in {b.key for b in built}]
        labels = {f.label: f.key for f in built if f.active}
        try:
            definition = TableDefinition(
                fields=tuple([*built, *missing]), identity=tuple(labels[x] for x in identity)
            )
        except KeyError:
            raise DataSpaceError("identity_field_invalid", 422) from None
        except ValueError as error:
            raise DataSpaceError(_reason(error), 422) from None
        row = self.store.update_table(
            table_id, expected_revision, name.strip(), description, definition, actor
        )
        self._changed(table_id)
        return table_view(row)

    def link_table(
        self,
        space_id: UUID,
        dataset_id: UUID,
        name: str | None,
        write: dict[str, Any] | None,
        actor: UUID,
    ) -> dict[str, Any]:
        """A table that reads an existing synced dataset (and optionally writes to its source)."""
        from .external import link_from_dataset

        self._require("create")
        self.authority.require("read", "dataset", dataset_id)
        self._space(space_id)
        dataset, revision = self._dataset_revision(dataset_id)
        definition, link = link_from_dataset(dataset, revision, write)
        table = self.store.create_table(
            space_id,
            (name or dataset.name).strip()[:80],
            dataset.description[:2000],
            definition,
            actor,
            "console",
            link=link,
        )
        return table_view(table)

    def set_link_write(self, table_id: UUID, write: dict[str, Any] | None) -> dict[str, Any]:
        from .external import _write_config

        self._require("update")
        table = self._table(table_id)
        link = table.get("link")
        if not link:
            raise DataSpaceError("linked_table_required", 409)
        if write and write.get("enabled") and len(link.get("primary_key") or []) == 0:
            raise DataSpaceError("linked_write_requires_primary_key", 422)
        return table_view(
            self.store.set_link(table_id, {**link, "write": _write_config(link["kind"], write)})
        )

    def _dataset_revision(self, dataset_id: UUID) -> tuple[Any, Any]:
        datasets = getattr(self.external, "datasets", None)
        if datasets is None:
            raise DataSpaceError("linked_storage_unavailable", 503)
        dataset = datasets.get(dataset_id)
        self._visible(dataset.tenant_id)
        confirmed = [r for r in datasets.revisions(dataset_id) if r.state == "confirmed"]
        if not confirmed:
            raise DataSpaceError("linked_dataset_unconfirmed", 409)
        latest = max(confirmed, key=lambda r: r.revision)
        if latest.definition.fetch_mode != "synced":
            raise DataSpaceError("linked_dataset_not_synced", 409)
        return dataset, latest

    def archive_table(self, table_id: UUID) -> dict[str, Any]:
        self._require("update")
        self._table(table_id)
        return table_view(self.store.archive_table(table_id))

    # -- records (console) --------------------------------------------------------------------
    def rows(self, table_id: UUID, spec: TableQuery) -> dict[str, Any]:
        self._require("read")
        table = self._table(table_id)
        definition = TableDefinition.model_validate(table["definition"])
        found = self.store.query(table_id, definition, spec)
        return {"total": found["total"], "rows": [row_view(definition, r) for r in found["rows"]]}

    def add_row(self, table_id: UUID, values: dict[str, Any], actor: UUID) -> dict[str, Any]:
        self._require("update")
        table = self._table(table_id)
        definition = TableDefinition.model_validate(table["definition"])
        data = _by_key(definition, values)
        check_required(definition, data)
        self._external_guard(table)
        with self.store.transaction() as c:
            row = self.store.insert_row(c, table_id, definition, data, actor, "console")
        self._changed(table_id)
        return row_view(definition, row)

    def update_row(
        self,
        table_id: UUID,
        row_id: UUID,
        version: int,
        values: dict[str, Any] | None,
        state: str | None,
        actor: UUID,
    ) -> dict[str, Any]:
        self._require("update")
        table = self._table(table_id)
        definition = TableDefinition.model_validate(table["definition"])
        changes = _by_key(definition, values or {})
        self._external_guard(table)
        with self.store.transaction() as c:
            row = self.store.update_row(
                c, table_id, definition, row_id, version, changes, state, actor, "console"
            )
            check_required(definition, row["data"])
        self._changed(table_id)
        return row_view(definition, row)

    def _external_guard(self, table: dict[str, Any]) -> None:
        if table.get("link"):
            raise DataSpaceError("linked_table_console_write", 409)

    def history(self, table_id: UUID, row_id: UUID | None, limit: int) -> list[dict[str, Any]]:
        self._require("read")
        table = self._table(table_id)
        definition = TableDefinition.model_validate(table["definition"])
        return [
            {
                "row_id": str(h["row_id"]),
                "version": h["version"],
                "state": h["state"],
                "via": h["via"],
                "changed_by": str(h["changed_by"]),
                "changed_at": h["changed_at"].isoformat(),
                "values": {f.key: display(f, h["data"].get(f.key)) for f in definition.fields},
                "proposal_id": str(h["proposal_id"]) if h["proposal_id"] else None,
            }
            for h in self.store.history(table_id, row_id, limit)
        ]

    def import_rows(
        self, table_id: UUID, headers: list[str], rows: list[list[str]], mode: str, actor: UUID
    ) -> dict[str, Any]:
        """mode: `append` inserts every row; `upsert` updates rows with the same identity."""
        self._require("update")
        table = self._table(table_id)
        self._external_guard(table)
        definition = TableDefinition.model_validate(table["definition"])
        if not rows:
            raise DataSpaceError("import_empty", 422)
        columns: list[TableField | None] = []
        for header in headers:
            try:
                columns.append(definition.by_label(header))
            except DataSpaceError:
                columns.append(None)
        if not any(columns):
            raise DataSpaceError("field_unknown", 422, "、".join(headers[:5]))
        inserted = updated = 0
        failures: list[dict[str, Any]] = []
        with self.store.transaction() as c:
            for number, values in enumerate(rows, start=2):
                try:
                    data = {
                        f.key: coerce(f, values[i] if i < len(values) else None)
                        for i, f in enumerate(columns)
                        if f is not None
                    }
                    identity = identity_of(definition, data)
                    existing = (
                        self.store.by_identity(table_id, identity)
                        if identity and mode == "upsert"
                        else None
                    )
                    with c.transaction():
                        if existing is not None:
                            row = self.store.update_row(
                                c,
                                table_id,
                                definition,
                                existing["id"],
                                None,
                                data,
                                None,
                                actor,
                                "import",
                            )
                            check_required(definition, row["data"])
                            updated += 1
                        else:
                            check_required(definition, data)
                            self.store.insert_row(c, table_id, definition, data, actor, "import")
                            inserted += 1
                except DataSpaceError as error:
                    if len(failures) < 50:
                        failures.append(
                            {"row": number, "reason": error_text(error.code, error.detail)}
                        )
        self._changed(table_id)
        return {
            "inserted": inserted,
            "updated": updated,
            "failed": len(failures),
            "failures": failures,
            "ignored_columns": [h for h, f in zip(headers, columns, strict=True) if f is None],
        }

    def create_from_file(
        self, space_id: UUID, name: str, headers: list[str], rows: list[list[str]], actor: UUID
    ) -> dict[str, Any]:
        """A new table whose text fields are the file's columns (types inferred), then the rows."""
        self._require("create")
        self._space(space_id)
        if not headers:
            raise DataSpaceError("import_empty", 422)
        fields = [
            FieldInput(label=h[:40], type=_infer([r[i] for r in rows if i < len(r)]))
            for i, h in enumerate(headers[:60])
        ]
        definition = definition_from(fields, [])
        table = self.store.create_table(space_id, name.strip(), "", definition, actor, "import")
        result = self.import_rows(
            table["id"], [f.label for f in fields], [r[:60] for r in rows], "append", actor
        )
        return {"table": table_view(self.store.table(table["id"])), **result}

    # -- proposals --------------------------------------------------------------------------
    def proposal(self, proposal_id: UUID, owner: UUID) -> dict[str, Any]:
        row = self.store.proposal(proposal_id)
        if row is None or row["owner_id"] != owner:
            raise DataSpaceError("proposal_not_found", 404)
        return self.proposal_view(row)

    def proposal_view(self, row: dict[str, Any]) -> dict[str, Any]:
        space = self.store.spaces_by_id([row["space_id"]]).get(row["space_id"])
        payload = row["payload"]
        view: dict[str, Any] = {
            "id": str(row["id"]),
            "state": row["state"],
            "kind": row["kind"],
            "space_name": space["name"] if space else "",
            "error": error_text(row["error_code"], (row["result"] or {}).get("detail", ""))
            if row["error_code"]
            else None,
            "result": row["result"],
        }
        if row["kind"] == "create_table":
            view |= {
                "table_name": payload["name"],
                "description": payload.get("description", ""),
                "fields": payload["fields"],
                "identity": payload.get("identity", []),
            }
            return view
        table = self.store.table(row["table_id"]) if row["table_id"] else None
        view["table_name"] = table["name"] if table else ""
        if row["kind"] == "add_fields":
            view["fields"] = payload["fields"]
            return view
        definition = TableDefinition.model_validate(table["definition"]) if table else None
        changes = []
        for change in payload["changes"]:
            item: dict[str, Any] = {"op": change["op"]}
            if definition is not None:
                if change.get("data") is not None:
                    item["values"] = {
                        f.label: display(f, change["data"][f.key])
                        for f in definition.fields
                        if f.key in change["data"]
                    }
                if change.get("set") is not None:
                    item["values"] = {
                        f.label: display(f, change["set"][f.key])
                        for f in definition.fields
                        if f.key in change["set"]
                    }
                if change.get("before") is not None:
                    item["before"] = labelled(definition, change["before"])
            changes.append(item)
        view["changes"] = changes
        return view

    def decline(self, proposal_id: UUID, owner: UUID) -> dict[str, Any]:
        with self.store.transaction() as c:
            row = self.store.lock_proposal(c, proposal_id)
            if row is None or row["owner_id"] != owner:
                raise DataSpaceError("proposal_not_found", 404)
            if row["state"] != "proposed":
                raise DataSpaceError("proposal_decided", 409)
            decided = self.store.decide(c, proposal_id, "declined", None, None)
        return self.proposal_view(decided)

    def confirm(self, proposal_id: UUID, owner: UUID) -> dict[str, Any]:
        touched: UUID | None = None
        external_job: tuple[dict[str, Any], dict[str, Any], TableDefinition] | None = None
        with self.store.transaction() as c:
            row = self.store.lock_proposal(c, proposal_id)
            if row is None or row["owner_id"] != owner:
                raise DataSpaceError("proposal_not_found", 404)
            if row["state"] != "proposed":
                raise DataSpaceError("proposal_decided", 409)
            linked = self._linked_target(c, row)
            if linked is not None:
                # The write leaves the platform: record "unknown" first, decide after the source answers.
                external_job = (row, *linked)
                decided = self.store.decide(
                    c, proposal_id, "unknown", {"detail": "正在写入外部数据源"}, None
                )
            else:
                try:
                    with c.transaction():
                        result, touched = self._apply(c, row)
                    decided = self.store.decide(c, proposal_id, "confirmed", result, None)
                except DataSpaceError as error:
                    touched = None
                    decided = self.store.decide(
                        c, proposal_id, "failed", {"detail": error.detail}, error.code
                    )
        if external_job is not None:
            decided = self._external_write(*external_job)
        if touched is not None:
            self._changed(touched)
        return self.proposal_view(decided)

    def _linked_target(
        self, c: Any, row: dict[str, Any]
    ) -> tuple[dict[str, Any], TableDefinition] | None:
        if row["kind"] != "rows" or row["table_id"] is None:
            return None
        table = c.execute(
            "SELECT id, tenant_id, name, definition, revision, link, archived_at FROM platform_data_space.tables WHERE id=%s",
            (row["table_id"],),
        ).fetchone()
        if table is None or not table["link"]:
            return None
        return table, TableDefinition.model_validate(table["definition"])

    def _external_write(
        self, row: dict[str, Any], table: dict[str, Any], definition: TableDefinition
    ) -> dict[str, Any]:
        from .external import ExternalUnknown

        state, result, code = "confirmed", None, None
        try:
            if table["archived_at"] is not None:
                raise DataSpaceError("data_table_not_found", 404)
            if self.external is None or not (table["link"].get("write") or {}).get("enabled"):
                raise DataSpaceError("external_write_disabled", 409)
            # the source is reached outside the request's platform transaction (dispatch rule)
            result = run_in_clean_thread(
                self.external.apply, table, definition, row["payload"]["changes"]
            )
        except ExternalUnknown as unknown:
            state, result, code = "unknown", {"detail": unknown.detail}, "external_write_unknown"
        except DataSpaceError as error:
            state, result, code = "failed", {"detail": error.detail}, error.code
        except Exception as error:  # noqa: BLE001 - an unexpected failure may have reached the source
            logger.warning("linked write failed unexpectedly: %s", type(error).__name__)
            state, result, code = (
                "unknown",
                {"detail": type(error).__name__},
                "external_write_unknown",
            )
        with self.store.transaction() as c:
            decided = c.execute(
                "UPDATE platform_data_space.proposals SET state=%s, result=%s, error_code=%s, decided_at=now()"
                " WHERE id=%s AND state='unknown' RETURNING id, tenant_id, space_id, table_id, kind, payload, state,"
                " owner_id, agent_id, conversation_id, turn_id, run_id, result, error_code, created_at, decided_at",
                (state, Jsonb(result) if result is not None else None, code, row["id"]),
            ).fetchone()
        return decided or (self.store.proposal(row["id"]) or row)

    def _apply(self, c: Any, row: dict[str, Any]) -> tuple[dict[str, Any], UUID | None]:
        payload, owner, pid = row["payload"], row["owner_id"], row["id"]
        if row["kind"] == "create_table":
            definition = definition_from(
                [FieldInput.model_validate(f) for f in payload["fields"]],
                payload.get("identity", []),
            )
            table = self.store.create_table(
                row["space_id"],
                payload["name"],
                payload.get("description", ""),
                definition,
                owner,
                "conversation",
                pid,
                connection=c,
            )
            return {"table_id": str(table["id"])}, table["id"]
        table = c.execute(
            "SELECT id, name, description, definition, revision, link, archived_at FROM platform_data_space.tables WHERE id=%s FOR UPDATE",
            (row["table_id"],),
        ).fetchone()
        if table is None or table["archived_at"] is not None:
            raise DataSpaceError("data_table_not_found", 404)
        definition = TableDefinition.model_validate(table["definition"])
        if row["kind"] == "add_fields":
            extended = with_fields(
                definition, [FieldInput.model_validate(f) for f in payload["fields"]]
            )
            self.store.update_table(
                table["id"],
                table["revision"],
                table["name"],
                table["description"],
                extended,
                owner,
                pid,
                connection=c,
            )
            return {"table_id": str(table["id"])}, table["id"]
        if table["link"]:
            raise DataSpaceError("external_write_disabled", 409)
        written: list[str] = []
        for change in payload["changes"]:
            data = _revalidate(definition, change.get("data") or change.get("set") or {})
            if change["op"] == "insert":
                check_required(definition, data)
                written.append(
                    str(
                        self.store.insert_row(
                            c, table["id"], definition, data, owner, "conversation", pid
                        )["id"]
                    )
                )
            else:
                updated = self.store.update_row(
                    c,
                    table["id"],
                    definition,
                    UUID(change["row_id"]),
                    change["version"],
                    data if change["op"] == "update" else None,
                    "inactive" if change["op"] == "deactivate" else None,
                    owner,
                    "conversation",
                    pid,
                )
                if change["op"] == "update":
                    check_required(definition, updated["data"])
                written.append(str(updated["id"]))
        return {"rows": written}, table["id"]


def _by_key(definition: TableDefinition, values: dict[str, Any]) -> dict[str, Any]:
    """Console input is keyed by field key; labels are accepted too."""
    keys = {f.key: f for f in definition.active()}
    out: dict[str, Any] = {}
    for name, value in values.items():
        field = keys.get(name) or definition.by_label(name)
        out[field.key] = coerce(field, value)
    return out


def _revalidate(definition: TableDefinition, data: dict[str, Any]) -> dict[str, Any]:
    keys = {f.key: f for f in definition.active()}
    out: dict[str, Any] = {}
    for key, value in data.items():
        if key not in keys:
            raise DataSpaceError("field_unknown", 422, key)
        out[key] = coerce(keys[key], value) if value is not None else None
    return out


def _infer(values: list[str]) -> Any:
    sample = [v.strip() for v in values if v and v.strip()][:200]
    if not sample:
        return "text"
    for kind in ("integer", "decimal", "date", "datetime"):
        probe = TableField(key="f1", label="x", type=kind)
        try:
            for v in sample:
                coerce(probe, v)
            return kind
        except DataSpaceError:
            continue
    return "text"


def query_limit(value: Any) -> int:
    try:
        return max(1, min(int(value), QUERY_LIMIT))
    except (TypeError, ValueError):
        return 20


__all__ = [
    "DataSpaceService",
    "error_text",
    "normalize_values",
    "row_view",
    "space_view",
    "table_view",
]
