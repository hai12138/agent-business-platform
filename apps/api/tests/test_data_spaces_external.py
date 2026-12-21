# ruff: noqa: E501
"""Data tables linked to a synced dataset (CR-DATA-SPACES-20261221 phase 3): reading the synced
copy, writing back to PostgreSQL / MySQL / REST, and the proposal states of an external write."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from test_analytics_postgres import ADMIN
from test_data_spaces import STUBS, UP
from test_datasets import drop_database, new_database

from agent_platform_api.data_spaces import external as ext
from agent_platform_api.data_spaces.domain import DataSpaceError
from agent_platform_api.data_spaces.service import DataSpaceService
from agent_platform_api.data_spaces.store import DataSpaceStore
from agent_platform_api.data_spaces.tools import DataTableTools
from agent_platform_api.datasets.domain import DatasetDefinition

MANAGES_TENANCY = True
pytestmark = [pytest.mark.integration, pytest.mark.skipif(ADMIN is None, reason="test DB required")]

DEFINITION = DatasetDefinition.model_validate({
    "fields": [
        {"source_name": "id", "label": "编号", "type": "integer"},
        {"source_name": "name", "label": "供应商", "type": "text"},
        {"source_name": "price", "label": "单价", "type": "decimal", "role": "measure"},
        {"source_name": "kind", "label": "品类", "type": "enum", "enum_values": ["服务器", "网络"]},
        {"source_name": "updated", "label": "更新时间", "type": "datetime"},
        {"source_name": "phone", "label": "电话", "type": "text", "classification": "Sensitive"},
    ],
    "primary_key": ["id"],
    "time_field": "updated",
})


def dataset(kind: str = "postgresql_relation") -> SimpleNamespace:
    return SimpleNamespace(id=uuid.uuid4(), tenant_id=None, name="供应商表", description="", kind=kind, source_id=uuid.uuid4(),
                           binding_id=uuid.uuid4(), binding_revision=1, locator={"schema": "src", "relation": "suppliers"})


REVISION = SimpleNamespace(revision=3, state="confirmed", definition=DEFINITION)


def test_a_link_takes_the_visible_fields_and_the_primary_key() -> None:
    definition, link = ext.link_from_dataset(dataset(), REVISION, {"enabled": True})
    assert [f.label for f in definition.fields] == ["编号", "供应商", "单价", "品类", "更新时间"]  # 电话 is Sensitive
    assert definition.identity == ("f1",) and link["primary_key"] == ["f1"] and link["columns"]["f2"] == "name"
    assert link["write"] == {"enabled": True}
    _d, rest = ext.link_from_dataset(dataset("rest_endpoint"), REVISION, {"enabled": True, "create": {"method": "POST", "path": "/v1/suppliers"}, "update": {"method": "PATCH", "path": "/v1/suppliers/{id}"}})
    assert rest["write"]["update"] == {"method": "PATCH", "path": "/v1/suppliers/{id}"}
    for bad in ({"enabled": True}, {"enabled": True, "create": {"method": "GET", "path": "/x"}}, {"enabled": True, "create": {"method": "POST", "path": "http://x"}}):
        with pytest.raises(DataSpaceError):
            ext.link_from_dataset(dataset("rest_endpoint"), REVISION, bad)
    keyless = SimpleNamespace(revision=1, definition=DEFINITION.model_copy(update={"primary_key": ()}))
    with pytest.raises(DataSpaceError, match="linked_write_requires_primary_key"):
        ext.link_from_dataset(dataset(), keyless, {"enabled": True})
    assert ext.link_from_dataset(dataset(), keyless, None)[1]["write"] is None


@pytest.fixture
def lab() -> Iterator[SimpleNamespace]:
    name, dsn = new_database("dspace_ext")
    try:
        tenant, owner, agent, conversation = (uuid.uuid4() for _ in range(4))
        with psycopg.connect(dsn) as c:
            c.execute(STUBS)
            c.execute(UP)
            c.execute("INSERT INTO platform_organization.organizations VALUES (%s)", (tenant,))
            c.execute("INSERT INTO platform_conversation.heads VALUES (%s,%s,%s,'runtime')", (conversation, owner, agent))
            # the synced copy in an analytics-shaped schema, and the source table itself
            c.execute("CREATE SCHEMA analytics; CREATE TABLE analytics.ext_tables (dataset_id uuid PRIMARY KEY, schema_name text, table_name text, columns jsonb)")
            c.execute("CREATE SCHEMA ext_copy; CREATE TABLE ext_copy.d_1 (c_id bigint, c_name text, c_price numeric, c_kind text, c_updated timestamptz, _synced_at timestamptz DEFAULT now(), _deleted_at timestamptz)")
            c.execute("INSERT INTO ext_copy.d_1 (c_id, c_name, c_price, c_kind, c_updated, _deleted_at) VALUES"
                      " (1,'华信',52000,'服务器','2026-12-01 10:00+08',NULL),(2,'联创',8800,'网络','2026-12-02 09:00+08',NULL),(3,'旧',1,'网络',NULL,now())")
            c.execute("CREATE SCHEMA src; CREATE TABLE src.suppliers (id bigint PRIMARY KEY, name text, price numeric, kind text, updated timestamptz, phone text)")
            c.execute("INSERT INTO src.suppliers VALUES (1,'华信',52000,'服务器',now(),'138'),(2,'联创',8800,'网络',now(),'139')")
        data = dataset()
        cols = {s: {"column": "c_" + s, "type": t, "active": True} for s, t in (("id", "integer"), ("name", "text"), ("price", "decimal"), ("kind", "enum"), ("updated", "datetime"))}
        with psycopg.connect(dsn) as c:
            c.execute("INSERT INTO analytics.ext_tables VALUES (%s,'ext_copy','d_1',%s)", (data.id, psycopg.types.json.Jsonb(cols)))
        enqueued: list[uuid.UUID] = []
        datasets = SimpleNamespace(get=lambda _i: data, revisions=lambda _i: (REVISION,))
        providers = SimpleNamespace(checked_binding=lambda ref, env: SimpleNamespace(kind="pg"), credentials=None)
        external = ext.ExternalTables(datasets, dsn, lambda: providers, SimpleNamespace(enqueue=lambda d, s, k, a: enqueued.append(d)))
        store = DataSpaceStore(dsn)

        class Allow:
            def require(self, *_a: Any) -> None:
                return None

        service = DataSpaceService(store, Allow(), external)
        space = service.create_space("采购资料", "", owner, tenant)
        table = service.link_table(uuid.UUID(space["id"]), data.id, None, {"enabled": True}, owner)
        yield SimpleNamespace(dsn=dsn, store=store, service=service, external=external, data=data, space=space, table=table,
                              owner=owner, agent=agent, conversation=conversation, enqueued=enqueued, providers=providers)
    finally:
        drop_database(name)


def test_linked_tables_read_the_synced_copy_with_the_same_query_rules(lab: SimpleNamespace) -> None:
    tools = DataTableTools(lab.service)
    kw = {"assembled": ((uuid.UUID(lab.space["id"]), "write"),), "conversation_id": lab.conversation, "turn_id": uuid.uuid4(), "run_id": uuid.uuid4(), "owner_id": lab.owner, "agent_id": lab.agent}
    found = tools.run("data_table_query", {"table": "供应商表", "sort": [{"field": "单价", "desc": True}]}, **kw)
    assert found["total"] == 2 and [r["供应商"] for r in found["rows"]] == ["华信", "联创"]  # the deleted row is left out
    assert found["rows"][0]["更新时间"] == "2026-12-01 10:00"
    assert tools.run("data_table_query", {"table": "供应商表", "filters": [{"field": "更新时间", "op": "lte", "value": "2026-12-01"}]}, **kw)["total"] == 1
    grouped = tools.run("data_table_query", {"table": "供应商表", "group_by": ["品类"], "metrics": [{"fn": "sum", "field": "单价"}]}, **kw)
    assert {r["品类"]: r["合计（单价）"] for r in grouped["rows"]} == {"服务器": 52000, "网络": 8800}
    with pytest.raises(DataSpaceError, match="linked_table_console_write"):
        lab.service.add_row(uuid.UUID(lab.table["id"]), {"供应商": "x"}, lab.owner)


def test_a_confirmed_linked_update_writes_one_source_row_and_queues_a_sync(lab: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    from agent_platform_api.integrations import postgres_catalog

    monkeypatch.setattr(postgres_catalog.PostgresCatalogReader, "_open", lambda self: psycopg.connect(lab.dsn))
    tools = DataTableTools(lab.service)
    kw = {"assembled": ((uuid.UUID(lab.space["id"]), "write"),), "conversation_id": lab.conversation, "turn_id": uuid.uuid4(), "run_id": uuid.uuid4(), "owner_id": lab.owner, "agent_id": lab.agent}
    proposed = tools.run("data_table_propose_rows", {"table": "供应商表", "changes": [{"action": "update", "match": {"供应商": "联创"}, "values": {"单价": 8500}}, {"action": "add", "values": {"编号": 9, "供应商": "鼎盛", "品类": "网络"}}]}, **kw)
    done = lab.service.confirm(uuid.UUID(proposed["proposal_id"]), lab.owner)
    assert done["state"] == "confirmed" and done["result"] == {"rows": 2, "external": True}
    with psycopg.connect(lab.dsn) as c:
        assert c.execute("SELECT price FROM src.suppliers WHERE id=2").fetchone() == (8500,)
        assert c.execute("SELECT name, kind FROM src.suppliers WHERE id=9").fetchone() == ("鼎盛", "网络")
    assert lab.enqueued == [lab.data.id]
    with psycopg.connect(lab.dsn) as c:
        c.execute("DELETE FROM src.suppliers WHERE id=1")
    stale = tools.run("data_table_propose_rows", {"table": "供应商表", "changes": [{"action": "update", "match": {"供应商": "华信"}, "values": {"单价": 1}}]}, **kw)
    failed = lab.service.confirm(uuid.UUID(stale["proposal_id"]), lab.owner)
    assert failed["state"] == "failed" and "没有恰好影响一行" in failed["error"]
    deactivate = tools.run("data_table_propose_rows", {"table": "供应商表", "changes": [{"action": "deactivate", "match": {"供应商": "联创"}}]}, **kw)
    refused = lab.service.confirm(uuid.UUID(deactivate["proposal_id"]), lab.owner)
    assert refused["state"] == "failed" and "不能在对话中停用" in refused["error"]
    with psycopg.connect(lab.dsn) as c:
        assert c.execute("SELECT count(*) FROM src.suppliers WHERE id=2").fetchone() == (1,)


def test_external_write_outcomes_become_failed_or_unknown_never_retried(lab: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    tools = DataTableTools(lab.service)
    kw = {"assembled": ((uuid.UUID(lab.space["id"]), "write"),), "conversation_id": lab.conversation, "turn_id": uuid.uuid4(), "run_id": uuid.uuid4(), "owner_id": lab.owner, "agent_id": lab.agent}
    calls: list[str] = []

    def unknown(*_a: Any) -> Any:
        calls.append("apply")
        raise ext.ExternalUnknown("写入超时，数据源可能已经保存")

    monkeypatch.setattr(lab.external, "apply", unknown)
    pid = uuid.UUID(tools.run("data_table_propose_rows", {"table": "供应商表", "changes": [{"action": "add", "values": {"编号": 7, "供应商": "甲"}}]}, **kw)["proposal_id"])
    view = lab.service.confirm(pid, lab.owner)
    assert view["state"] == "unknown" and "结果未知" in view["error"] and calls == ["apply"]
    with pytest.raises(DataSpaceError, match="proposal_decided"):
        lab.service.confirm(pid, lab.owner)
    assert calls == ["apply"]
    lab.store.set_link(uuid.UUID(lab.table["id"]), {**lab.store.table(uuid.UUID(lab.table["id"]))["link"], "write": None})
    with pytest.raises(Exception, match="external_write_disabled"):
        tools.run("data_table_propose_rows", {"table": "供应商表", "changes": [{"action": "update", "match": {"供应商": "华信"}, "values": {"单价": 1}}]}, **kw)


def test_mysql_and_rest_writes_send_parameterised_statements_and_requests(monkeypatch: pytest.MonkeyPatch) -> None:
    executed: list[tuple[str, list[Any]]] = []

    class Cursor:
        rowcount = 1

        def execute(self, statement: str, params: list[Any]) -> None:
            executed.append((statement, params))

    class Connection:
        committed = False

        def cursor(self) -> Cursor:
            return Cursor()

        def commit(self) -> None:
            Connection.committed = True

        def rollback(self) -> None:
            pass

        def close(self) -> None:
            pass

    from agent_platform_api.integrations import configuration, mysql_conn

    monkeypatch.setattr(mysql_conn, "open_mysql", lambda *a, **k: Connection())
    binding = configuration.MysqlBinding.model_construct()
    data = dataset("mysql_relation")
    table = SimpleNamespace()
    _d, link = ext.link_from_dataset(data, REVISION, {"enabled": True})
    tables = ext.ExternalTables(SimpleNamespace(get=lambda _i: data), None, lambda: SimpleNamespace(checked_binding=lambda r, e: binding, credentials=None))
    definition, _l = ext.link_from_dataset(data, REVISION, None)
    stamp = datetime(2026, 12, 21, 1, 30, tzinfo=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    result = tables.apply({"link": link, "id": table}, definition, [
        {"op": "insert", "data": {"f1": 5, "f2": "鼎盛`; DROP", "f5": stamp}},
        {"op": "update", "row_id": "x", "version": 1, "before": {"f1": 2, "f2": "联创"}, "set": {"f3": 8500}},
    ])
    assert result["rows"] == 2 and Connection.committed
    assert executed[0][0] == "INSERT INTO `src`.`suppliers` (`id`, `name`, `updated`) VALUES (%s, %s, %s)"
    assert executed[0][1][1] == "鼎盛`; DROP" and executed[0][1][2] == datetime(2026, 12, 21, 9, 30)  # local time for MySQL
    assert executed[1] == ("UPDATE `src`.`suppliers` SET `price` = %s WHERE `id` = %s", [8500, 2])

    from agent_platform_api.integrations import rest_rows

    sent: list[tuple[str, str, bytes]] = []
    monkeypatch.setattr(rest_rows.RestRowReader, "__init__", lambda self, b, c: None)
    monkeypatch.setattr(rest_rows.RestRowReader, "_auth", lambda self: ({"Authorization": "Bearer t"}, []))
    statuses = iter([201, 500])
    monkeypatch.setattr(rest_rows.RestRowReader, "_http", lambda self, target, headers, method, body: (sent.append((method, target, body)), (next(statuses), {}, b"{}"))[1])
    rest = dataset("rest_endpoint")
    _r, rest_link = ext.link_from_dataset(rest, REVISION, {"enabled": True, "create": {"method": "POST", "path": "/v1/suppliers"}, "update": {"method": "PATCH", "path": "/v1/suppliers/{id}"}})
    tables = ext.ExternalTables(SimpleNamespace(get=lambda _i: rest), None, lambda: SimpleNamespace(checked_binding=lambda r, e: object(), credentials=None))
    with pytest.raises(ext.ExternalUnknown, match="前 1 条已写入"):
        tables.apply({"link": rest_link, "id": table}, definition, [
            {"op": "insert", "data": {"f1": 5, "f2": "鼎盛"}},
            {"op": "update", "row_id": "x", "version": 1, "before": {"f1": 2, "f2": "联创"}, "set": {"f3": 8500}},
        ])
    assert sent[0][0:2] == ("POST", "/v1/suppliers") and b'"name": "\\u9f0e\\u76db"' not in sent[0][2] and "鼎盛".encode() in sent[0][2]
    assert sent[1][0:2] == ("PATCH", "/v1/suppliers/2") and sent[1][2] == b'{"price": 8500}'


def test_a_confirm_inside_a_request_transaction_still_reaches_the_source(lab: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    """The confirm route runs inside the request's platform transaction; source drivers refuse to
    dispatch there, so the write must leave that context."""
    from agent_platform_api.persistence.connection import (
        platform_connection,
        require_standalone_dispatch,
    )

    calls: list[str] = []

    def apply(*_a: Any) -> dict[str, Any]:
        require_standalone_dispatch()
        calls.append("apply")
        return {"rows": 1, "external": True}

    monkeypatch.setattr(lab.external, "apply", apply)
    tools = DataTableTools(lab.service)
    kw = {"assembled": ((uuid.UUID(lab.space["id"]), "write"),), "conversation_id": lab.conversation, "turn_id": uuid.uuid4(), "run_id": uuid.uuid4(), "owner_id": lab.owner, "agent_id": lab.agent}
    pid = uuid.UUID(tools.run("data_table_propose_rows", {"table": "供应商表", "changes": [{"action": "add", "values": {"编号": 8, "供应商": "乙"}}]}, **kw)["proposal_id"])
    with platform_connection(lab.dsn):
        view = lab.service.confirm(pid, lab.owner)
    assert view["state"] == "confirmed" and calls == ["apply"]
