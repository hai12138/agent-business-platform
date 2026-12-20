# ruff: noqa: E501
"""Data spaces (CR-DATA-SPACES-20261221): tables, records, history, queries, conversation
proposals confirmed by their owner, and migration 0172 up/down."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from test_analytics_postgres import ADMIN
from test_datasets import drop_database, new_database

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.data_spaces.domain import (
    DataSpaceError,
    FieldInput,
    TableDefinition,
    TableQuery,
    coerce,
    definition_from,
)
from agent_platform_api.data_spaces.service import DataSpaceService
from agent_platform_api.data_spaces.store import DataSpaceStore
from agent_platform_api.data_spaces.tools import DataTableTools

MANAGES_TENANCY = True
pytestmark = [pytest.mark.integration, pytest.mark.skipif(ADMIN is None, reason="test DB required")]
ROOT = Path(__file__).resolve().parents[3]
UP = (ROOT / "migrations/platform/0172_data_spaces.up.sql").read_text()
DOWN = (ROOT / "migrations/platform/0172_data_spaces.down.sql").read_text()
STUBS = """
CREATE SCHEMA platform_organization;
CREATE TABLE platform_organization.organizations (id uuid PRIMARY KEY);
CREATE SCHEMA platform_conversation;
CREATE TABLE platform_conversation.heads (id uuid PRIMARY KEY, owner_id uuid, agent_id uuid, mode text);
CREATE TABLE platform_conversation.session_attachment_calls (id uuid PRIMARY KEY, tool_name text NOT NULL
    CONSTRAINT session_attachment_calls_tool_name_check CHECK (tool_name IN ('current_time')));
CREATE SCHEMA platform_channel_wechat;
CREATE TABLE platform_channel_wechat.conversations (id uuid PRIMARY KEY);
"""


class Allow:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def require(self, action: str, resource: str, _id: Any) -> None:
        assert resource == "dataset"
        self.calls.append(action)


@pytest.fixture
def lab() -> Iterator[SimpleNamespace]:
    name, dsn = new_database("dspace")
    try:
        tenant, owner, agent, conversation = (uuid.uuid4() for _ in range(4))
        with psycopg.connect(dsn) as c:
            c.execute(STUBS)
            c.execute(UP)
            c.execute("INSERT INTO platform_organization.organizations VALUES (%s)", (tenant,))
            c.execute(
                "INSERT INTO platform_conversation.heads VALUES (%s,%s,%s,'runtime')",
                (conversation, owner, agent),
            )
        store = DataSpaceStore(dsn)
        changed: list[uuid.UUID] = []
        service = DataSpaceService(store, Allow(), on_change=changed.append)
        yield SimpleNamespace(
            dsn=dsn,
            store=store,
            service=service,
            tenant=tenant,
            owner=owner,
            agent=agent,
            conversation=conversation,
            changed=changed,
        )
    finally:
        drop_database(name)


FIELDS = [
    FieldInput(label="供应商", type="text", required=True),
    FieldInput(label="品类", type="enum", enum_values=("服务器", "网络设备", "办公用品")),
    FieldInput(label="单价", type="decimal"),
    FieldInput(label="交期天数", type="integer"),
    FieldInput(label="资质到期", type="date"),
]


def setup_table(lab: SimpleNamespace) -> tuple[dict[str, Any], dict[str, Any]]:
    space = lab.service.create_space("采购资料", "", lab.owner, lab.tenant)
    table = lab.service.create_table(
        uuid.UUID(space["id"]), "供应目录", "", FIELDS, ["供应商"], lab.owner
    )
    return space, table


def tools_for(
    lab: SimpleNamespace, space: dict[str, Any], access: str = "build"
) -> tuple[DataTableTools, dict[str, Any]]:
    kwargs = {
        "assembled": ((uuid.UUID(space["id"]), access),),
        "conversation_id": lab.conversation,
        "turn_id": uuid.uuid4(),
        "run_id": uuid.uuid4(),
        "owner_id": lab.owner,
        "agent_id": lab.agent,
    }
    return DataTableTools(lab.service), kwargs


def test_values_are_normalised_for_exact_comparison() -> None:
    definition = definition_from(
        FIELDS
        + [FieldInput(label="启用", type="boolean"), FieldInput(label="更新时间", type="datetime")],
        [],
    )
    f = {x.label: x for x in definition.fields}
    assert coerce(f["单价"], "1,250.50") == 1250.5 and coerce(f["交期天数"], "7") == 7
    assert coerce(f["资质到期"], "2027/3/1") == "2027-03-01"
    assert coerce(f["启用"], "是") is True and coerce(f["启用"], "否") is False
    assert coerce(f["更新时间"], "2026-12-21 09:30") == "2026-12-21T01:30:00Z"
    assert coerce(f["供应商"], "  ") is None
    for field, bad in (
        ("交期天数", "7.5"),
        ("品类", "家具"),
        ("资质到期", "明天"),
        ("单价", "abc"),
    ):
        with pytest.raises(DataSpaceError) as caught:
            coerce(f[field], bad)
        assert caught.value.code == "value_invalid" and caught.value.detail == field
    with pytest.raises(DataSpaceError, match="duplicate_field_label"):
        definition_from([FieldInput(label="a"), FieldInput(label="a")], [])


def test_console_records_history_identity_and_queries(lab: SimpleNamespace) -> None:
    space, table = setup_table(lab)
    tid = uuid.UUID(table["id"])
    keys = {f["label"]: f["key"] for f in table["fields"]}
    rows = [
        ("华信科技", "服务器", 52000, 15, "2027-06-30"),
        ("联创网络", "网络设备", 8800, 7, "2026-12-31"),
        ("鼎盛办公", "办公用品", 120, 3, "2027-01-15"),
        ("华信网络", "网络设备", 9600, 10, None),
    ]
    for name, kind, price, days, until in rows:
        lab.service.add_row(
            tid,
            {"供应商": name, "品类": kind, "单价": price, "交期天数": days, "资质到期": until},
            lab.owner,
        )
    with pytest.raises(DataSpaceError) as dup:
        lab.service.add_row(tid, {"供应商": "华信科技 "}, lab.owner)
    assert dup.value.code == "data_row_duplicate"
    with pytest.raises(DataSpaceError, match="value_required"):
        lab.service.add_row(tid, {"品类": "服务器"}, lab.owner)
    q = lambda **kw: lab.service.rows(tid, TableQuery.model_validate(kw))  # noqa: E731
    assert q(filters=[{"field": "品类", "op": "eq", "value": "网络设备"}])["total"] == 2
    assert (
        q(
            filters=[{"field": "交期天数", "op": "lte", "value": 10}],
            sort=[{"field": "单价", "desc": True}],
        )["rows"][0]["values"][keys["供应商"]]
        == "华信网络"
    )
    assert q(filters=[{"field": "供应商", "op": "contains", "value": "华信"}])["total"] == 2
    assert q(filters=[{"field": "资质到期", "op": "lt", "value": "2027-01-01"}])["total"] == 1
    assert q(filters=[{"field": "资质到期", "op": "empty"}])["total"] == 1
    assert q(filters=[{"field": "品类", "op": "in", "value": ["服务器", "办公用品"]}])["total"] == 2
    assert q(search="鼎盛")["total"] == 1
    assert (
        q(filters=[{"field": "供应商", "op": "eq", "value": "华信科技"}])["total"] == 1
    )  # case/trim-insensitive text equality
    row = q(filters=[{"field": "供应商", "op": "eq", "value": "鼎盛办公"}])["rows"][0]
    updated = lab.service.update_row(
        tid, uuid.UUID(row["id"]), row["version"], {"单价": "135"}, None, lab.owner
    )
    assert updated["version"] == 2 and updated["values"][keys["单价"]] == 135
    with pytest.raises(DataSpaceError, match="data_row_changed"):
        lab.service.update_row(tid, uuid.UUID(row["id"]), 1, {"单价": 1}, None, lab.owner)
    lab.service.update_row(tid, uuid.UUID(row["id"]), 2, None, "inactive", lab.owner)
    assert q()["total"] == 3 and q(include_inactive=True)["total"] == 4
    history = lab.service.history(tid, uuid.UUID(row["id"]), 10)
    assert [h["version"] for h in history] == [3, 2, 1] and history[0]["state"] == "inactive"
    lab.service.add_row(
        tid, {"供应商": "鼎盛办公", "品类": "办公用品"}, lab.owner
    )  # identity freed once inactive
    with psycopg.connect(lab.dsn) as c, pytest.raises(psycopg.errors.CheckViolation):
        c.execute("UPDATE platform_data_space.row_history SET via='console'")
    assert lab.changed.count(tid) >= 6


def test_table_fields_only_grow_and_identity_reindexes(lab: SimpleNamespace) -> None:
    _space, table = setup_table(lab)
    tid = uuid.UUID(table["id"])
    lab.service.add_row(tid, {"供应商": "甲", "品类": "服务器"}, lab.owner)
    lab.service.add_row(tid, {"供应商": "乙", "品类": "服务器"}, lab.owner)
    fields = [{"key": f["key"], "label": f["label"]} for f in table["fields"]] + [
        {"label": "联系人", "type": "text"}
    ]
    changed = lab.service.update_table(tid, 1, "供应目录", "说明", fields, ["供应商"], lab.owner)
    assert changed["revision"] == 2 and changed["fields"][-1] == {
        **changed["fields"][-1],
        "key": "f6",
        "label": "联系人",
    }
    without = [{"key": f["key"], "label": f["label"]} for f in changed["fields"][1:]]
    removed = lab.service.update_table(tid, 2, "供应目录", "", without, [], lab.owner)
    assert any(
        f["key"] == "f1" for f in removed["fields"]
    )  # omitted fields are kept, never removed
    with pytest.raises(DataSpaceError, match="identity_has_duplicates"):
        lab.service.update_table(
            tid, removed["revision"], "供应目录", "", without, ["品类"], lab.owner
        )
    with pytest.raises(DataSpaceError, match="data_table_revision_conflict"):
        lab.service.update_table(tid, 1, "供应目录", "", without, [], lab.owner)


def test_import_appends_upserts_and_creates_tables_from_files(lab: SimpleNamespace) -> None:
    space, table = setup_table(lab)
    tid = uuid.UUID(table["id"])
    result = lab.service.import_rows(
        tid,
        ["供应商", "单价", "备注"],
        [["甲", "10"], ["乙", "x"], ["丙", "30"]],
        "append",
        lab.owner,
    )
    assert (result["inserted"], result["failed"], result["ignored_columns"]) == (2, 1, ["备注"])
    assert result["failures"][0]["row"] == 3 and "单价" in result["failures"][0]["reason"]
    again = lab.service.import_rows(
        tid, ["供应商", "单价"], [["甲", "11"], ["丁", "40"]], "upsert", lab.owner
    )
    assert (again["inserted"], again["updated"]) == (1, 1)
    made = lab.service.create_from_file(
        uuid.UUID(space["id"]),
        "价格表",
        ["型号", "价格", "上市日期"],
        [["A1", "12.5", "2026-01-02"], ["B2", "8", "2026-03-04"]],
        lab.owner,
    )
    assert [f["type"] for f in made["table"]["fields"]] == ["text", "decimal", "date"] and made[
        "inserted"
    ] == 2


def test_agent_tools_query_propose_and_owner_confirms(lab: SimpleNamespace) -> None:
    space, table = setup_table(lab)
    tid = uuid.UUID(table["id"])
    lab.service.add_row(
        tid, {"供应商": "华信科技", "品类": "服务器", "单价": 52000, "交期天数": 15}, lab.owner
    )
    lab.service.add_row(
        tid, {"供应商": "联创网络", "品类": "网络设备", "单价": 8800, "交期天数": 7}, lab.owner
    )
    tools, kw = tools_for(lab, space)
    listed = tools.run("data_table_list", {}, **kw)
    assert listed["spaces"][0]["tables"][0]["identity"] == ["供应商"]
    assert (
        "供应目录（供应商、品类、单价、交期天数、资质到期；唯一标识：供应商）"
        in tools.catalog_line(tools.offered(kw["assembled"]))
    )
    found = tools.run(
        "data_table_query",
        {"table": "供应目录", "filters": [{"field": "交期天数", "op": "lte", "value": 10}]},
        **kw,
    )
    assert (
        found["total"] == 1
        and found["rows"][0]["供应商"] == "联创网络"
        and found["columns"][0] == "供应商"
    )
    grouped = tools.run(
        "data_table_query",
        {
            "table": "采购资料/供应目录",
            "group_by": ["品类"],
            "metrics": [{"fn": "count"}, {"fn": "avg", "field": "单价"}],
        },
        **kw,
    )
    assert grouped["kind"] == "aggregate" and {r["品类"] for r in grouped["rows"]} == {
        "服务器",
        "网络设备",
    }
    with pytest.raises(AgentError, match="data_row_duplicate"):
        tools.run(
            "data_table_propose_rows",
            {"table": "供应目录", "changes": [{"action": "add", "values": {"供应商": "华信科技"}}]},
            **kw,
        )
    with pytest.raises(AgentError, match="data_row_not_found"):
        tools.run(
            "data_table_propose_rows",
            {
                "table": "供应目录",
                "changes": [
                    {"action": "update", "match": {"供应商": "无此人"}, "values": {"单价": 1}}
                ],
            },
            **kw,
        )
    proposed = tools.run(
        "data_table_propose_rows",
        {
            "table": "供应目录",
            "changes": [
                {
                    "action": "add",
                    "values": {"供应商": "鼎盛办公", "品类": "办公用品", "单价": "120"},
                },
                {"action": "update", "match": {"供应商": "联创网络"}, "values": {"单价": 8500}},
            ],
        },
        **kw,
    )
    assert proposed["summary"] == "新增 1 条、修改 1 条"
    pid = uuid.UUID(proposed["proposal_id"])
    view = lab.service.proposal(pid, lab.owner)
    assert (
        view["state"] == "proposed"
        and view["changes"][1]["before"]["单价"] == 8800
        and view["changes"][1]["values"] == {"单价": 8500}
    )
    with pytest.raises(DataSpaceError, match="proposal_not_found"):
        lab.service.confirm(pid, uuid.uuid4())
    done = lab.service.confirm(pid, lab.owner)
    assert done["state"] == "confirmed" and len(done["result"]["rows"]) == 2
    with pytest.raises(DataSpaceError, match="proposal_decided"):
        lab.service.confirm(pid, lab.owner)
    assert (
        tools.run(
            "data_table_query",
            {
                "table": "供应目录",
                "filters": [{"field": "供应商", "op": "eq", "value": "联创网络"}],
            },
            **kw,
        )["rows"][0]["单价"]
        == 8500
    )
    history = lab.service.history(tid, None, 10)
    assert history[0]["via"] == "conversation" and history[0]["proposal_id"] == str(pid)


def test_stale_proposals_fail_and_access_levels_are_enforced(lab: SimpleNamespace) -> None:
    space, table = setup_table(lab)
    tid = uuid.UUID(table["id"])
    row = lab.service.add_row(tid, {"供应商": "甲", "单价": 1}, lab.owner)
    tools, kw = tools_for(lab, space, "write")
    pid = uuid.UUID(
        tools.run(
            "data_table_propose_rows",
            {
                "table": "供应目录",
                "changes": [{"action": "update", "row_id": row["id"], "values": {"单价": 2}}],
            },
            **kw,
        )["proposal_id"]
    )
    lab.service.update_row(tid, uuid.UUID(row["id"]), 1, {"单价": 3}, None, lab.owner)
    failed = lab.service.confirm(pid, lab.owner)
    assert failed["state"] == "failed" and "已被他人修改" in failed["error"]
    with pytest.raises(AgentError, match="data_space_access_denied"):
        tools.run(
            "data_table_propose_table",
            {
                "space": "采购资料",
                "action": "create",
                "table": "新表",
                "fields": [{"label": "名称", "type": "text"}],
            },
            **kw,
        )
    read_tools, read_kw = tools_for(lab, space, "read")
    with pytest.raises(AgentError, match="data_space_access_denied"):
        read_tools.run(
            "data_table_propose_rows",
            {"table": "供应目录", "changes": [{"action": "add", "values": {"供应商": "乙"}}]},
            **read_kw,
        )
    assert read_tools.run(
        "data_table_propose_rows",
        {"table": "供应目录", "changes": [{"action": "add", "values": {"供应商": "乙"}}]},
        **{**kw, "evaluation": True},
    )["message"]
    other = dict(kw, owner_id=uuid.uuid4())
    with pytest.raises(AgentError, match="data_table_conversation_unavailable"):
        tools.run(
            "data_table_propose_rows",
            {"table": "供应目录", "changes": [{"action": "add", "values": {"供应商": "乙"}}]},
            **other,
        )


def test_conversation_creates_tables_and_adds_fields(lab: SimpleNamespace) -> None:
    space = lab.service.create_space("项目资料", "", lab.owner, lab.tenant)
    tools, kw = tools_for(lab, space)
    created = tools.run(
        "data_table_propose_table",
        {
            "space": "项目资料",
            "action": "create",
            "table": "联系人",
            "description": "项目联系人",
            "fields": [
                {"label": "姓名", "type": "text", "required": True},
                {"label": "电话", "type": "text"},
            ],
            "identity": ["姓名"],
        },
        **kw,
    )
    confirmed = lab.service.confirm(uuid.UUID(created["proposal_id"]), lab.owner)
    assert confirmed["state"] == "confirmed"
    table = lab.store.table(uuid.UUID(confirmed["result"]["table_id"]))
    assert table["created_via"] == "conversation" and TableDefinition.model_validate(
        table["definition"]
    ).identity == ("f1",)
    added = tools.run(
        "data_table_propose_table",
        {
            "space": "项目资料",
            "action": "add_fields",
            "table": "联系人",
            "fields": [{"label": "职务", "type": "text"}],
        },
        **kw,
    )
    assert lab.service.confirm(uuid.UUID(added["proposal_id"]), lab.owner)["state"] == "confirmed"
    assert [f["label"] for f in lab.service.table(table["id"])["fields"]] == [
        "姓名",
        "电话",
        "职务",
    ]
    declined = tools.run(
        "data_table_propose_table",
        {
            "space": "项目资料",
            "action": "create",
            "table": "会议",
            "fields": [{"label": "主题", "type": "text"}],
        },
        **kw,
    )
    assert lab.service.decline(uuid.UUID(declined["proposal_id"]), lab.owner)["state"] == "declined"
    lab.service.archive_space(uuid.UUID(space["id"]))
    assert tools.offered(kw["assembled"]) == []


def test_migration_down_refuses_retained_spaces(lab: SimpleNamespace) -> None:
    setup_table(lab)
    with (
        psycopg.connect(lab.dsn) as c,
        pytest.raises(psycopg.errors.RaiseException, match="data spaces retained"),
    ):
        c.execute(DOWN)


def test_migration_down_restores_an_empty_installation() -> None:
    name, dsn = new_database("dspace_down")
    try:
        with psycopg.connect(dsn) as c:
            c.execute(STUBS)
            c.execute(UP)
            c.execute(DOWN)
            assert c.execute("SELECT to_regnamespace('platform_data_space')").fetchone() == (None,)
    finally:
        drop_database(name)


def test_form_fields_can_require_an_active_record_of_a_data_table(lab: SimpleNamespace) -> None:
    from agent_platform_api.business.domain import DataField
    from agent_platform_api.runtime import fields as runtime_fields
    from agent_platform_api.runtime.domain import RuntimeValidationError

    _space, table = setup_table(lab)
    tid = uuid.UUID(table["id"])
    lab.service.add_row(tid, {"供应商": "华信科技", "品类": "服务器"}, lab.owner)
    row = lab.service.add_row(tid, {"供应商": "旧供应商"}, lab.owner)
    lab.service.update_row(tid, uuid.UUID(row["id"]), 1, None, "inactive", lab.owner)
    assert lab.store.value_exists(tid, "f1", " 华信科技 ") and not lab.store.value_exists(tid, "f1", "旧供应商")
    assert lab.store.options(tid, "f1", "华", 10) == ["华信科技"] and lab.store.options(tid, "f1; DROP", "", 10) == []
    assert lab.store.referenced_by_business(tid) is False  # no business schema in this database
    with psycopg.connect(lab.dsn) as c:
        c.execute("CREATE SCHEMA platform_business; CREATE TABLE platform_business.revisions (blueprint jsonb);"
                  " CREATE TABLE platform_business.versions (snapshot jsonb)")
        assert lab.store.referenced_by_business(tid) is False
        c.execute("INSERT INTO platform_business.revisions VALUES (%s)", (psycopg.types.json.Jsonb({"fields": [{"validation": {"reference": {"table_id": str(tid), "field": "f1"}}}]}),))
    assert lab.store.referenced_by_business(tid) is True
    field = DataField.model_validate({
        "id": str(uuid.uuid4()), "name": "供应商", "field_type": "choice", "required": True,
        "validation": {"reference": {"table_id": str(tid), "field": "f1"}},
        "source": {"kind": "PlatformOwned"},
    })
    plain = DataField.model_validate({**field.model_dump(mode="json"), "validation": {}})
    assert "reference" not in plain.model_dump(mode="json")["validation"]  # absent stays absent (hash-stable)
    runtime_fields.set_reference_check(None)
    with pytest.raises(RuntimeValidationError, match="reference_check_unavailable"):
        runtime_fields.validate_fields((field,), {str(field.id): "华信科技"})
    runtime_fields.set_reference_check(lab.store.value_exists)
    try:
        runtime_fields.validate_fields((field,), {str(field.id): "华信科技"})
        with pytest.raises(RuntimeValidationError, match="reference_value_unknown"):
            runtime_fields.validate_fields((field,), {str(field.id): "旧供应商"})
    finally:
        runtime_fields.set_reference_check(None)
