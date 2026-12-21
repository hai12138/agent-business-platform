# ruff: noqa: E501
"""The agent's data-table tools (CR-DATA-SPACES-20261221), offered when the agent version
assembled data spaces. Reading acts at once; every change is a proposal the conversation owner
confirms on the card (or by replying “确认” in WeChat)."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from pydantic import ValidationError

from agent_platform_api.agent.errors import AgentError

from .domain import (
    ACCESS_RANK,
    ACCESS_TEXT,
    MAX_ROWS_PER_PROPOSAL,
    QUERY_LIMIT,
    TYPE_TEXT,
    DataSpaceError,
    FieldInput,
    QueryFilter,
    TableDefinition,
    TableQuery,
    check_required,
    definition_from,
    identity_of,
    labelled,
    normalize_values,
    with_fields,
)
from .service import DataSpaceService, error_text

LIST = "data_table_list"
QUERY = "data_table_query"
PROPOSE_ROWS = "data_table_propose_rows"
PROPOSE_TABLE = "data_table_propose_table"
DATA_TABLE_TOOL_NAMES = (LIST, QUERY, PROPOSE_ROWS, PROPOSE_TABLE)
CATALOG_MAX = 3000
EVALUATION_MESSAGE = "自动测试中不新增或修改资料库数据。"
PROPOSAL_NOTE = "提议已展示给用户，需用户点击“确认”（微信里回复“确认”）后才生效；回复时说明已生成提议、等待确认，不要说已保存。"
DATA_TABLE_LINE = (
    "你可以使用资料库中的数据表。规则："
    "1. 资料库里的数据只能来自工具结果：回答任何关于记录、数量、统计、某条记录是否存在的问题前，"
    "必须先调用 data_table_query（列出记录用筛选和排序；统计用 group_by 加 metrics 的 count/sum/avg/min/max），"
    "只依据本轮工具结果作答；查不到就如实说明，绝不编造记录、品类或数字，也不要凭之前的对话内容推算。"
    "2. 用户要求新增、修改或停用记录时，本轮立即调用 data_table_propose_rows（工具生成的确认卡片就是确认步骤，"
    "不要先用文字列出变更再问用户是否确认；修改前的取值以工具结果为准）；需要新建表或给表加字段时调用 "
    "data_table_propose_table（仅在有“可建表”权限的资料库）。只有工具返回了 proposal_id 才能说“已生成提议”，"
    "没有调用工具时不得这样说。提议由用户在卡片上确认，你看不到确认结果，不要说之前的提议仍在等待确认。"
    "3. 查询结果会以表格展示给用户，回复时概括要点即可。"
)

_FILTER = {
    "type": "object",
    "properties": {
        "field": {"type": "string", "description": "字段名"},
        "op": {
            "type": "string",
            "enum": ["eq", "ne", "gt", "gte", "lt", "lte", "contains", "in", "empty", "not_empty"],
        },
        "value": {"description": "取值；in 时为数组；日期用 YYYY-MM-DD"},
    },
    "required": ["field", "op"],
    "additionalProperties": False,
}
_FIELD = {
    "type": "object",
    "properties": {
        "label": {"type": "string", "description": "字段名，1 到 40 个字符"},
        "type": {
            "type": "string",
            "enum": list(TYPE_TEXT),
            "description": "text 文本；integer 整数；decimal 小数；boolean 是/否；date 日期；datetime 时间；enum 枚举",
        },
        "enum_values": {
            "type": "array",
            "items": {"type": "string"},
            "description": "枚举可选值（enum）",
        },
        "required": {"type": "boolean"},
        "description": {"type": "string"},
    },
    "required": ["label", "type"],
    "additionalProperties": False,
}
DATA_TABLE_TOOLS: tuple[dict[str, Any], ...] = (
    {
        "name": LIST,
        "description": "列出可用资料库中的数据表、字段与权限。",
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
    {
        "name": QUERY,
        "description": "查询一张数据表：按条件筛选、排序、取若干条记录；或按字段分组统计（count/sum/avg/min/max）。",
        "parameters": {
            "type": "object",
            "properties": {
                "table": {"type": "string", "description": "数据表名（同名时写“资料库/表名”）"},
                "filters": {"type": "array", "items": _FILTER, "description": "全部满足的筛选条件"},
                "search": {"type": "string", "description": "在全部字段中模糊查找的关键词（可选）"},
                "sort": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {"field": {"type": "string"}, "desc": {"type": "boolean"}},
                        "required": ["field"],
                        "additionalProperties": False,
                    },
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": QUERY_LIMIT,
                    "description": "返回条数，默认 20",
                },
                "fields": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "只返回这些字段（可选）",
                },
                "group_by": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "分组字段（统计时）",
                },
                "metrics": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "fn": {"type": "string", "enum": ["count", "sum", "avg", "min", "max"]},
                            "field": {"type": "string"},
                        },
                        "required": ["fn"],
                        "additionalProperties": False,
                    },
                    "description": "统计项；填写后返回统计结果而不是记录",
                },
            },
            "required": ["table"],
            "additionalProperties": False,
        },
    },
    {
        "name": PROPOSE_ROWS,
        "description": (
            "用户要求新增、修改或停用记录时立即调用：生成提议并在对话中显示确认卡片（一次最多 20 条），"
            "用户在卡片上确认后才写入。不要先用文字复述再等用户同意——这个卡片就是确认步骤。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "table": {"type": "string", "description": "数据表名"},
                "changes": {
                    "type": "array",
                    "minItems": 1,
                    "maxItems": MAX_ROWS_PER_PROPOSAL,
                    "items": {
                        "type": "object",
                        "properties": {
                            "action": {"type": "string", "enum": ["add", "update", "deactivate"]},
                            "values": {
                                "type": "object",
                                "description": "字段名 -> 新值（add/update）",
                            },
                            "match": {
                                "type": "object",
                                "description": "定位要修改或停用的记录：字段名 -> 取值（优先用唯一标识字段）",
                            },
                            "row_id": {
                                "type": "string",
                                "description": "记录ID（来自 data_table_query 的 _id，可代替 match）",
                            },
                        },
                        "required": ["action"],
                        "additionalProperties": False,
                    },
                },
            },
            "required": ["table", "changes"],
            "additionalProperties": False,
        },
    },
    {
        "name": PROPOSE_TABLE,
        "description": (
            "用户要求新建数据表或给表增加字段时立即调用：生成提议并显示确认卡片，用户确认后生效"
            "（需要“可建表”权限）。不要先用文字复述再等用户同意——这个卡片就是确认步骤。"
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "space": {"type": "string", "description": "资料库名称"},
                "action": {"type": "string", "enum": ["create", "add_fields"]},
                "table": {
                    "type": "string",
                    "description": "数据表名：create 时为新表名，add_fields 时为已有表名",
                },
                "description": {"type": "string", "description": "数据表用途说明（create）"},
                "fields": {"type": "array", "items": _FIELD, "minItems": 1, "maxItems": 60},
                "identity": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "唯一标识字段名（create，可选，用于查重和定位记录）",
                },
            },
            "required": ["space", "action", "table", "fields"],
            "additionalProperties": False,
        },
    },
)


def _fail(error: DataSpaceError) -> AgentError:
    return AgentError((error.code + (":" + error.detail if error.detail else ""))[:120])


class DataTableTools:
    def __init__(self, service: DataSpaceService, external: Any = None) -> None:
        self.service, self.store, self._external = service, service.store, external

    @property
    def external(self) -> Any:
        return self._external if self._external is not None else self.service.external

    # -- offer ------------------------------------------------------------------------------
    def offered(self, assembled: tuple[tuple[UUID, str], ...]) -> list[dict[str, Any]]:
        """The assembled spaces that still exist, with their tables (catalog for the prompt)."""
        if not assembled:
            return []
        access = dict(assembled)
        spaces = self.store.spaces_by_id(list(access))
        live = [s for s in spaces.values() if s["archived_at"] is None]
        tables = self.store.tables_in([s["id"] for s in live])
        return [
            {
                "space": space,
                "access": access[space["id"]],
                "tables": [t for t in tables if t["space_id"] == space["id"]],
            }
            for space in sorted(live, key=lambda s: s["created_at"])
        ]

    def catalog_line(self, offered: list[dict[str, Any]]) -> str:
        if not offered:
            return ""
        lines = []
        for item in offered:
            parts = []
            for table in item["tables"]:
                definition = TableDefinition.model_validate(table["definition"])
                labels = {f.key: f.label for f in definition.fields}
                fields = "、".join(f.label for f in definition.active())
                key = (
                    "；唯一标识：" + "、".join(labels[k] for k in definition.identity)
                    if definition.identity
                    else ""
                )
                parts.append(f"{table['name']}（{fields}{key}）")
            lines.append(
                f"资料库「{item['space']['name']}」（{ACCESS_TEXT[item['access']]}）："
                + ("；".join(parts) or "暂无数据表")
            )
        return ("可用资料库：" + "\n".join(lines))[:CATALOG_MAX] + "\n"

    # -- dispatch ---------------------------------------------------------------------------
    def run(
        self,
        name: str,
        args: dict[str, Any],
        *,
        assembled: tuple[tuple[UUID, str], ...],
        conversation_id: UUID,
        turn_id: UUID,
        run_id: UUID,
        owner_id: UUID,
        agent_id: UUID,
        evaluation: bool = False,
    ) -> dict[str, Any]:
        offered = self.offered(assembled)
        try:
            if name == LIST:
                if args:
                    raise AgentError("session_tool_input_invalid")
                return {"spaces": [self._space_view(item) for item in offered]}
            if name == QUERY:
                return self._query(offered, args)
            if evaluation:
                return {"message": EVALUATION_MESSAGE}
            head = self.store.conversation(conversation_id)
            if head is None or head["owner_id"] != owner_id:
                raise AgentError("data_table_conversation_unavailable")
            context = {
                "owner_id": owner_id,
                "agent_id": agent_id,
                "conversation_id": conversation_id,
                "turn_id": turn_id,
                "run_id": run_id,
            }
            if name == PROPOSE_ROWS:
                return self._propose_rows(offered, args, context)
            if name == PROPOSE_TABLE:
                return self._propose_table(offered, args, context)
        except DataSpaceError as error:
            raise _fail(error) from None
        except ValidationError:
            raise AgentError("session_tool_input_invalid") from None
        raise AgentError("session_tool_input_invalid")

    @staticmethod
    def _space_view(item: dict[str, Any]) -> dict[str, Any]:
        tables = []
        for table in item["tables"]:
            definition = TableDefinition.model_validate(table["definition"])
            labels = {f.key: f.label for f in definition.fields}
            tables.append(
                {
                    "table": table["name"],
                    "description": table["description"],
                    "fields": [
                        {
                            "label": f.label,
                            "type": f.type,
                            **({"enum_values": list(f.enum_values)} if f.enum_values else {}),
                            **({"required": True} if f.required else {}),
                            **({"description": f.description} if f.description else {}),
                        }
                        for f in definition.active()
                    ],
                    "identity": [labels[k] for k in definition.identity],
                    **({"linked": True} if table.get("link") else {}),
                }
            )
        return {
            "space": item["space"]["name"],
            "access": ACCESS_TEXT[item["access"]],
            "tables": tables,
        }

    def _resolve(
        self, offered: list[dict[str, Any]], name: Any, need: str
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        if not isinstance(name, str) or not name.strip():
            raise AgentError("session_tool_input_invalid")
        text = name.strip()
        space_name, _, table_name = text.rpartition("/")
        found = [
            (item, table)
            for item in offered
            for table in item["tables"]
            if (
                table["name"] == (table_name or text)
                and (not space_name or item["space"]["name"] == space_name)
            )
            or str(table["id"]) == text
        ]
        if not found:
            raise AgentError("data_table_unknown:" + text[:60])
        if len(found) > 1:
            raise AgentError("data_table_ambiguous:请写成“资料库/表名”")
        item, table = found[0]
        if ACCESS_RANK[item["access"]] < ACCESS_RANK[need]:
            raise AgentError(
                "data_space_access_denied:资料库「"
                + item["space"]["name"][:30]
                + "」为"
                + ACCESS_TEXT[item["access"]]
            )
        return item, table

    # -- query ------------------------------------------------------------------------------
    def _query(self, offered: list[dict[str, Any]], args: dict[str, Any]) -> dict[str, Any]:
        if set(args) - {
            "table",
            "filters",
            "search",
            "sort",
            "limit",
            "fields",
            "group_by",
            "metrics",
        }:
            raise AgentError("session_tool_input_invalid")
        item, table = self._resolve(offered, args.get("table"), "read")
        definition = TableDefinition.model_validate(table["definition"])
        limit = args.get("limit", 20)
        if type(limit) is not int:
            raise AgentError("session_tool_input_invalid")
        spec = TableQuery.model_validate(
            {
                "filters": args.get("filters") or [],
                "search": args.get("search") or None,
                "sort": args.get("sort") or [],
                "limit": max(1, min(limit, QUERY_LIMIT)),
                "group_by": args.get("group_by") or [],
                "metrics": args.get("metrics") or [],
            }
        )
        selected = [definition.by_label(x) for x in (args.get("fields") or [])] or list(
            definition.active()
        )
        title = item["space"]["name"] + "/" + table["name"]
        found = (
            self.external.query(table, definition, spec)
            if table.get("link") and self.external is not None
            else self.store.query(table["id"], definition, spec)
        )
        if spec.metrics:
            groups = found["groups"]
            columns = [g.label for g in groups] + [
                {"count": "记录数", "sum": "合计", "avg": "平均", "min": "最小", "max": "最大"}[
                    m.fn
                ]
                + (f"（{m.field}）" if m.field else "")
                for m in spec.metrics
            ]
            rows = []
            for row in found["aggregates"]:
                values = [row.get("g" + str(i)) for i in range(len(groups))] + [
                    _number(row.get("m" + str(i))) for i in range(len(spec.metrics))
                ]
                rows.append(dict(zip(columns, values, strict=True)))
            return {"table": title, "kind": "aggregate", "columns": columns, "rows": rows}
        columns = [f.label for f in selected]
        rows = []
        for row in found["rows"]:
            shown = labelled(definition, row["data"])
            rows.append({"_id": str(row["id"]), **{c: shown.get(c) for c in columns}})
        return {
            "table": title,
            "kind": "rows",
            "columns": columns,
            "rows": rows,
            "total": found["total"],
            **(
                {"note": f"共 {found['total']} 条，只返回前 {len(rows)} 条"}
                if found["total"] > len(rows)
                else {}
            ),
        }

    # -- proposals --------------------------------------------------------------------------
    def _propose_rows(
        self, offered: list[dict[str, Any]], args: dict[str, Any], context: dict[str, Any]
    ) -> dict[str, Any]:
        if set(args) - {"table", "changes"} or not isinstance(args.get("changes"), list):
            raise AgentError("session_tool_input_invalid")
        changes_in = args["changes"]
        if not 1 <= len(changes_in) <= MAX_ROWS_PER_PROPOSAL:
            raise AgentError("data_table_too_many_changes")
        item, table = self._resolve(offered, args.get("table"), "write")
        definition = TableDefinition.model_validate(table["definition"])
        changes: list[dict[str, Any]] = []
        seen: set[str] = set()
        for raw in changes_in:
            if not isinstance(raw, dict) or set(raw) - {"action", "values", "match", "row_id"}:
                raise AgentError("session_tool_input_invalid")
            action = raw.get("action")
            values = raw.get("values") or {}
            if not isinstance(values, dict):
                raise AgentError("session_tool_input_invalid")
            if action == "add":
                data = normalize_values(definition, values, partial=False)
                identity = identity_of(definition, data)
                if identity is not None:
                    if identity in seen or (
                        not table.get("link") and self.store.by_identity(table["id"], identity)
                    ):
                        raise DataSpaceError(
                            "data_row_duplicate",
                            409,
                            "、".join(
                                f"{k}={v}"
                                for k, v in labelled(definition, data).items()
                                if k in _identity_labels(definition)
                            )
                            + "，请改为修改",
                        )
                    seen.add(identity)
                changes.append({"op": "insert", "data": data})
                continue
            if action not in ("update", "deactivate"):
                raise AgentError("session_tool_input_invalid")
            target = self._locate(table, definition, raw)
            entry: dict[str, Any] = {
                "op": action,
                "row_id": str(target["id"]),
                "version": target["version"],
                "before": target["data"],
            }
            if action == "update":
                update = normalize_values(definition, values, partial=True)
                if not update:
                    raise AgentError("data_table_nothing_to_change")
                check_required(definition, {**target["data"], **update})
                entry["set"] = update
            changes.append(entry)
        proposal = self.store.add_proposal(
            {
                "tenant_id": table["tenant_id"],
                "space_id": item["space"]["id"],
                "table_id": table["id"],
                "kind": "rows",
                "payload": {
                    "table_id": str(table["id"]),
                    "revision": table["revision"],
                    "changes": changes,
                },
                **context,
            }
        )
        counts = {
            op: sum(1 for c in changes if c["op"] == op)
            for op in ("insert", "update", "deactivate")
        }
        summary = "、".join(
            f"{text} {counts[op]} 条"
            for op, text in (("insert", "新增"), ("update", "修改"), ("deactivate", "停用"))
            if counts[op]
        )
        return {
            "proposal_id": str(proposal["id"]),
            "table": table["name"],
            "summary": summary,
            "note": PROPOSAL_NOTE,
        }

    def _locate(
        self, table: dict[str, Any], definition: TableDefinition, raw: dict[str, Any]
    ) -> dict[str, Any]:
        linked = bool(table.get("link"))
        if linked and (self.external is None or not table["link"].get("write")):
            raise DataSpaceError("external_write_disabled", 409)
        if raw.get("row_id") and not linked:
            try:
                row: dict[str, Any] = self.store.row(table["id"], UUID(str(raw["row_id"])))
            except ValueError:
                raise AgentError("session_tool_input_invalid") from None
            if row["state"] != "active":
                raise DataSpaceError("data_row_not_found", 404)
            return row
        match = raw.get("match")
        if not isinstance(match, dict) or not match:
            raise AgentError("data_table_match_required")
        spec = TableQuery(
            filters=tuple(QueryFilter(field=str(k), op="eq", value=v) for k, v in match.items()),
            limit=5,
        )
        found = (
            self.external.query(table, definition, spec)
            if linked
            else self.store.query(table["id"], definition, spec)
        )
        if found["total"] == 0:
            raise DataSpaceError(
                "data_row_not_found", 404, "、".join(f"{k}={v}" for k, v in match.items())[:80]
            )
        if found["total"] > 1:
            candidates = "；".join(
                "_id="
                + str(r["id"])
                + " "
                + "，".join(
                    f"{k}:{v}" for k, v in list(labelled(definition, r["data"]).items())[:4]
                )
                for r in found["rows"][:3]
            )
            raise AgentError(
                ("data_row_ambiguous:匹配到多条，请用 row_id 指定：" + candidates)[:120]
            )
        located: dict[str, Any] = found["rows"][0]
        return located

    def _propose_table(
        self, offered: list[dict[str, Any]], args: dict[str, Any], context: dict[str, Any]
    ) -> dict[str, Any]:
        if set(args) - {"space", "action", "table", "description", "fields", "identity"}:
            raise AgentError("session_tool_input_invalid")
        space_name, action = args.get("space"), args.get("action")
        item = next((x for x in offered if x["space"]["name"] == space_name), None)
        if item is None:
            raise AgentError("data_space_unknown:" + str(space_name)[:60])
        if item["access"] != "build":
            raise AgentError(
                "data_space_access_denied:资料库「" + item["space"]["name"][:30] + "」没有建表权限"
            )
        fields = [FieldInput.model_validate(f) for f in (args.get("fields") or [])]
        name = str(args.get("table") or "").strip()
        if not fields or not 1 <= len(name) <= 80:
            raise AgentError("session_tool_input_invalid")
        if action == "create":
            identity = [str(x) for x in (args.get("identity") or [])]
            definition_from(fields, identity)
            if any(t["name"] == name for t in item["tables"]):
                raise DataSpaceError("data_table_name_taken", 409, name)
            payload = {
                "name": name,
                "description": str(args.get("description") or "")[:2000],
                "fields": [f.model_dump(mode="json") for f in fields],
                "identity": identity,
            }
            proposal = self.store.add_proposal(
                {
                    "tenant_id": item["space"]["tenant_id"],
                    "space_id": item["space"]["id"],
                    "table_id": None,
                    "kind": "create_table",
                    "payload": payload,
                    **context,
                }
            )
            return {
                "proposal_id": str(proposal["id"]),
                "table": name,
                "summary": f"新建数据表（{len(fields)} 个字段）",
                "note": PROPOSAL_NOTE,
            }
        if action != "add_fields":
            raise AgentError("session_tool_input_invalid")
        _item, table = self._resolve([item], name, "build")
        if table.get("link"):
            raise DataSpaceError("external_write_disabled", 409)
        with_fields(TableDefinition.model_validate(table["definition"]), fields)
        proposal = self.store.add_proposal(
            {
                "tenant_id": table["tenant_id"],
                "space_id": item["space"]["id"],
                "table_id": table["id"],
                "kind": "add_fields",
                "payload": {
                    "table_id": str(table["id"]),
                    "revision": table["revision"],
                    "fields": [f.model_dump(mode="json") for f in fields],
                },
                **context,
            }
        )
        return {
            "proposal_id": str(proposal["id"]),
            "table": name,
            "summary": f"增加 {len(fields)} 个字段",
            "note": PROPOSAL_NOTE,
        }


def _identity_labels(definition: TableDefinition) -> set[str]:
    labels = {f.key: f.label for f in definition.fields}
    return {labels[k] for k in definition.identity}


def _number(value: Any) -> Any:
    if value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return value
    return int(number) if number.is_integer() else round(number, 4)


def tool_error_text(code: str) -> str:
    head, _, detail = code.partition(":")
    return error_text(head, detail)
