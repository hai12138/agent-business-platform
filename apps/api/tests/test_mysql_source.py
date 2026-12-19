# ruff: noqa: E501, F811
"""MySQL sources with parity to PostgreSQL: catalog, structure, errors, sync, live pushdown, TLS rule.

The database tests need a MySQL 8 server: set ABP_TEST_MYSQL_URL=mysql://root:password@host:port
(a disposable server; every test creates and drops its own database and user)."""

from __future__ import annotations

import os
import uuid
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from urllib.parse import urlsplit

import psycopg
import pymysql
import pytest
from pydantic import ValidationError
from test_dataqa_live import MODEL, REGIONS, QueryFilter, definition, request
from test_dataset_sync import Password, config, run, syncing, target  # noqa: F401
from test_datasets import create_dataset, stack  # noqa: F401

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.dataqa.live import LiveDataset, LiveReport, LiveRunner, source_dialect
from agent_platform_api.dataqa.live_guard import SourceGuard
from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.typemap import map_mysql_type, map_source_type
from agent_platform_api.integrations.configuration import MysqlBinding, PgBinding
from agent_platform_api.integrations.mysql_catalog import parse_enum
from agent_platform_api.integrations.mysql_rows import MysqlRowReader
from agent_platform_api.integrations.network import is_private_or_loopback, plaintext_allowed

ROOT = Path(__file__).resolve().parents[3]
UP170 = (ROOT / "migrations/platform/0170_mysql_kinds.up.sql").read_text()
DOWN170 = (ROOT / "migrations/platform/0170_mysql_kinds.down.sql").read_text()
URL = os.getenv("ABP_TEST_MYSQL_URL")
needs_mysql = pytest.mark.skipif(not URL, reason="ABP_TEST_MYSQL_URL not set")

DDL = [
    "CREATE TABLE orders (id INT PRIMARY KEY COMMENT '编号', region VARCHAR(20) COMMENT '区域', amount DECIMAL(10,2), secret VARCHAR(40), created_at DATETIME,"
    " status ENUM('new','paid') NOT NULL DEFAULT 'new', flag TINYINT(1) DEFAULT 0, big BIGINT UNSIGNED, note TEXT, meta JSON) COMMENT='订单表'",
    "CREATE TABLE regions (region VARCHAR(20) PRIMARY KEY, manager VARCHAR(40))",
    "CREATE TABLE regions_dup (region VARCHAR(20), manager VARCHAR(40))",
    "CREATE TABLE no_key (a INT, b INT)",
    "CREATE VIEW v_orders AS SELECT id, region FROM orders",
]


class Admin:
    def __init__(self) -> None:
        parts = urlsplit(URL or "")
        self.host, self.port = parts.hostname or "127.0.0.1", parts.port or 3306
        self.user, self.password = parts.username or "root", parts.password or ""

    def connect(self, database: str | None = None) -> Any:
        return pymysql.connect(
            host=self.host,
            port=self.port,
            user=self.user,
            password=self.password,
            database=database,
            charset="utf8mb4",
            autocommit=True,
        )


@pytest.fixture
def mysql_db() -> Iterator[SimpleNamespace]:
    admin = Admin()
    name, user = "abp_t_" + uuid.uuid4().hex[:10], "abp_u_" + uuid.uuid4().hex[:8]
    with admin.connect() as c, c.cursor() as cur:
        cur.execute(f"CREATE DATABASE `{name}` CHARACTER SET utf8mb4")
        cur.execute(f"CREATE USER '{user}'@'%' IDENTIFIED BY 'pw1'")
        cur.execute(f"GRANT SELECT ON `{name}`.* TO '{user}'@'%'")
    with admin.connect(name) as c, c.cursor() as cur:
        for statement in DDL:
            cur.execute(statement)
        cur.executemany(
            "INSERT INTO orders (id, region, amount, secret, created_at, status, flag, big, note, meta) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
            [
                (
                    i,
                    "north" if i % 2 == 0 else "south",
                    i * 1.5,
                    f"token-{i}",
                    f"2026-12-{1 + i % 28:02d} 10:00:00",
                    "paid" if i % 3 == 0 else "new",
                    i % 2,
                    2**63 + i if i == 1 else i,
                    None if i % 5 == 0 else f"n{i}",
                    f'{{"k": {i}}}',
                )
                for i in range(1, 51)
            ],
        )
        cur.executemany(
            "INSERT INTO regions VALUES (%s,%s)", [("north", "王经理"), ("south", "李经理")]
        )
        cur.executemany(
            "INSERT INTO regions_dup VALUES (%s,%s)",
            [("north", "王经理"), ("north", "赵经理"), ("south", "李经理")],
        )
        cur.execute("INSERT INTO no_key VALUES (1,1)")
    try:
        yield SimpleNamespace(admin=admin, name=name, user=user, binding=binding(admin, name, user))
    finally:
        with admin.connect() as c, c.cursor() as cur:
            cur.execute(f"DROP DATABASE IF EXISTS `{name}`")
            cur.execute(f"DROP USER IF EXISTS '{user}'@'%'")


def binding(admin: Admin, name: str, user: str, **extra: Any) -> MysqlBinding:
    return MysqlBinding(
        id=uuid.uuid4(),
        revision=1,
        source_id=uuid.uuid4(),
        host=admin.host,
        port=admin.port,
        database=name,
        username=user,
        credential_ref=uuid.uuid4(),
        approved_addresses=("127.0.0.1",),
        table_name="orders",
        columns=("id",),
        **extra,
    )


def reader(db: SimpleNamespace, password: str = "pw1", **extra: Any) -> MysqlRowReader:
    return MysqlRowReader(
        db.binding.model_copy(update=extra) if extra else db.binding, Password(password)
    )  # type: ignore[arg-type]


# -- pure rules (no server) --------------------------------------------------------------------
def test_type_mapping_enum_values_and_dialect_dispatch() -> None:
    mapped = {
        t: map_mysql_type(t)
        for t in (
            "tinyint(1)",
            "tinyint(4)",
            "bit(1)",
            "int unsigned",
            "bigint unsigned",
            "bigint",
            "year",
            "decimal(10,2)",
            "double",
            "float",
            "date",
            "datetime(3)",
            "timestamp",
            "time",
            "varchar(20)",
            "text",
            "json",
            "enum('a','b')",
            "set('x','y')",
            "blob",
        )
    }
    assert mapped == {
        "tinyint(1)": "boolean", "tinyint(4)": "integer", "bit(1)": "boolean", "int unsigned": "integer", "bigint unsigned": "decimal", "bigint": "integer", "year": "integer",
        "decimal(10,2)": "decimal", "double": "decimal", "float": "decimal", "date": "date", "datetime(3)": "datetime", "timestamp": "datetime", "time": "text", "varchar(20)": "text",
        "text": "text", "json": "text", "enum('a','b')": "text", "set('x','y')": "text", "blob": "text",
    }  # fmt: skip
    assert (
        map_source_type("mysql", "tinyint(1)") == "boolean"
        and map_source_type("postgres", "tinyint(1)") == "text"
        and map_source_type("postgres", "bigint") == "integer"
    )
    assert (
        parse_enum("enum('待付款','已付款','it''s')") == ["待付款", "已付款", "it's"]
        and parse_enum("varchar(3)") == []
    )


def test_plaintext_is_for_private_networks_only_in_both_databases() -> None:
    assert [
        is_private_or_loopback(a)
        for a in (
            "127.0.0.1",
            "10.1.2.3",
            "172.16.0.1",
            "172.31.255.255",
            "192.168.1.1",
            "172.32.0.1",
            "8.8.8.8",
            "100.64.0.1",
            "::1",
        )
    ] == [True, True, True, True, True, False, False, False, True]
    assert (
        plaintext_allowed(["10.0.0.5", "192.168.0.9"])
        and not plaintext_allowed(["10.0.0.5", "8.8.8.8"])
        and not plaintext_allowed([])
    )
    base = {
        "id": uuid.uuid4(),
        "revision": 1,
        "source_id": uuid.uuid4(),
        "host": "db.internal",
        "credential_ref": uuid.uuid4(),
        "table_name": "t",
        "columns": ("a",),
    }
    for tls in ("disable", "require"):
        for kind, extra in (
            ("mysql", {"database": "d", "username": "u"}),
            ("pg", {"database": "d", "username": "u", "schema_name": "public", "port": 5432}),
        ):
            make = (
                (lambda extra=extra, **kw: MysqlBinding(**base, **extra, **kw))
                if kind == "mysql"
                else (lambda extra=extra, **kw: PgBinding(**base, **extra, **kw))
            )
            assert make(approved_addresses=("10.0.0.5",), tls=tls).tls == tls
            with pytest.raises(ValidationError, match="private networks"):
                make(approved_addresses=("8.8.8.8",), tls=tls)
            with pytest.raises(ValidationError, match="private networks"):
                make(approved_addresses=("10.0.0.5", "203.0.113.9"), tls=tls)
            assert (
                make(approved_addresses=("8.8.8.8",)).tls == "verify-full"
            )  # the default stays verified
            assert "tls" not in make(approved_addresses=("8.8.8.8",)).model_dump(mode="json")


def test_the_mysql_binding_refuses_platform_databases_and_bad_shapes() -> None:
    base = {
        "id": uuid.uuid4(),
        "revision": 1,
        "source_id": uuid.uuid4(),
        "host": "h",
        "username": "u",
        "credential_ref": uuid.uuid4(),
        "approved_addresses": ("10.0.0.5",),
        "table_name": "t",
        "columns": ("a",),
    }
    for name in (
        "mysql",
        "sys",
        "information_schema",
        "performance_schema",
        "platform",
        "keycloak",
    ):
        with pytest.raises(ValidationError):
            MysqlBinding(**base, database=name)
    with pytest.raises(ValidationError):
        MysqlBinding(**base, database="d", operation="insert")
    with pytest.raises(ValidationError):
        MysqlBinding(**{**base, "columns": ("a", "a")}, database="d")
    assert MysqlBinding(**base, database="shop").schema_name == "shop"


def test_postgres_sql_is_transpiled_for_a_mysql_source_only() -> None:
    statement = 'SELECT date_trunc(\'month\', "t"."d") AS m, SUM("t"."x"::numeric) FROM "shop"."orders" AS t GROUP BY 1'
    assert source_dialect(SimpleNamespace(dialect="postgres"), statement) == statement
    out = source_dialect(SimpleNamespace(dialect="mysql"), statement)
    assert "`" in out and '"t"' not in out and "::" not in out


def test_migration_0170_widens_the_kinds_and_down_refuses_retained_mysql(
    stack: SimpleNamespace,
) -> None:
    with psycopg.connect(stack.meta) as c:
        c.execute(UP170)
        mysql_source = uuid.uuid4()
        c.execute(
            "INSERT INTO platform_integration.sources VALUES (%s,%s,%s)",
            (mysql_source, psycopg.types.json.Jsonb({"kind": "mysql"}), stack.tenant),
        )
    with psycopg.connect(stack.meta) as c, pytest.raises(psycopg.Error):
        c.execute(
            "INSERT INTO platform_integration.sources VALUES (%s,%s,%s)",
            (uuid.uuid4(), psycopg.types.json.Jsonb({"kind": "oracle"}), stack.tenant),
        )
    with psycopg.connect(stack.meta) as c, pytest.raises(psycopg.Error, match="retained"):
        c.execute(DOWN170)
    with psycopg.connect(stack.meta) as c:
        c.execute("DELETE FROM platform_integration.sources WHERE id = %s", (mysql_source,))
        c.execute(DOWN170)
        c.execute(UP170)


# -- against a MySQL server ----------------------------------------------------------------------
@needs_mysql
def test_catalog_lists_relations_and_reads_structure_like_postgres(
    mysql_db: SimpleNamespace,
) -> None:
    r = reader(mysql_db)
    relations = {x["name"]: x for x in r.list_relations()}
    assert (
        {"orders", "regions", "v_orders", "no_key"} <= set(relations)
        and relations["orders"]["comment"] == "订单表"
        and relations["v_orders"]["kind"] == "view"
        and relations["v_orders"]["comment"] == ""
    )
    structure = r.read_structure(mysql_db.name, "orders")
    by = {c["name"]: c for c in structure["columns"]}
    assert (
        structure["primary_key"] == ["id"]
        and structure["comment"] == "订单表"
        and structure["dialect"] == "mysql"
        and by["region"]["comment"] == "区域"
    )
    assert (
        by["status"]["enum_values"] == ["new", "paid"]
        and by["status"]["stats"]["common_values"] == ["new", "paid"]
        and by["id"]["not_null"] is True
    )
    assert by["region"]["stats"] == {
        "null_fraction": 0.0,
        "distinct": 2.0,
        "common_values": ["north", "south"],
    }
    assert (
        by["note"]["stats"]["null_fraction"] == 0.2
        and "stats" not in by["meta"]
        and by["amount"]["stats"]["common_values"] == []
    )
    hidden = r.read_structure(mysql_db.name, "orders", ["region"])
    assert "stats" not in {c["name"]: c for c in hidden["columns"]}["region"]
    manager = {c["name"]: c for c in r.read_structure(mysql_db.name, "regions")["columns"]}[
        "manager"
    ]
    assert manager["stats"]["common_values"] == ["李经理", "王经理"]
    with pytest.raises(CapabilityConflict, match="relation_not_found"):
        r.read_structure(mysql_db.name, "missing")
    with pytest.raises(CapabilityConflict, match="relation_not_found"):
        r.read_structure("other_db", "orders")


@needs_mysql
def test_driver_errors_become_stable_codes_and_select_privilege_is_checked_at_structure(
    mysql_db: SimpleNamespace,
) -> None:
    with pytest.raises(CapabilityConflict, match="auth_failed"):
        reader(mysql_db, "bad").list_relations()
    with pytest.raises(
        CapabilityConflict, match="permission_denied"
    ):  # MySQL does not reveal existence
        reader(mysql_db, database="no_such_db_x").list_relations()
    with pytest.raises(CapabilityConflict, match="network_unreachable"):
        reader(mysql_db, port=1).list_relations()
    with pytest.raises(CapabilityConflict, match="destination_not_approved"):
        reader(mysql_db, approved_addresses=("10.255.255.1",)).list_relations()
    write_only = "abp_w_" + uuid.uuid4().hex[:8]
    with mysql_db.admin.connect() as c, c.cursor() as cur:
        cur.execute(f"CREATE USER '{write_only}'@'%' IDENTIFIED BY 'pw1'")
        cur.execute(f"GRANT INSERT ON `{mysql_db.name}`.orders TO '{write_only}'@'%'")
    try:
        with pytest.raises(CapabilityConflict, match="permission_denied"):
            reader(mysql_db, username=write_only).read_structure(mysql_db.name, "orders")
    finally:
        with mysql_db.admin.connect() as c, c.cursor() as cur:
            cur.execute(f"DROP USER '{write_only}'@'%'")


@needs_mysql
def test_row_reads_are_read_only_bounded_and_typed(mysql_db: SimpleNamespace) -> None:
    r = reader(mysql_db)
    assert (
        sum(len(b) for b in r.read_full(mysql_db.name, "orders", ["id", "flag", "big", "meta"], 7))
        == 50
    )
    first = next(
        iter(r.read_full(mysql_db.name, "orders", ["id", "amount", "flag", "created_at"]))
    )[0]
    assert (
        first[0] == 1 and str(first[1]) == "1.50" and first[2] in (0, 1) and first[3].year == 2026
    )
    pages = list(
        r.read_incremental(
            mysql_db.name, "orders", ["id", "created_at"], "created_at", ["id"], batch=12
        )
    )
    flat = [row for p in pages for row in p]
    assert len(flat) == 50 and flat == sorted(flat, key=lambda row: (row[1], row[0]))
    after = list(
        r.read_incremental(
            mysql_db.name, "orders", ["id", "created_at"], "created_at", ["id"], after=flat[39][1]
        )
    )
    assert 0 < sum(len(p) for p in after) < 50
    assert r.key_is_unique(mysql_db.name, "regions", ["region"]) and not r.key_is_unique(
        mysql_db.name, "regions_dup", ["region"]
    )
    assert (
        len(
            r.read_filtered(
                mysql_db.name, "orders", ["id"], [("region", ["north"]), ("id", [2, 3, 4])], 100
            )
        )
        == 2
    )
    assert r.read_filtered(mysql_db.name, "orders", ["id"], [("id", [])], 10) == []
    assert (
        len(
            r.read_filtered(
                mysql_db.name,
                "orders",
                ["id"],
                [],
                10,
                time_range=("created_at", "2026-12-05", "2026-12-07"),
            )
        )
        >= 1
    )
    assert len(r.read_filtered(mysql_db.name, "orders", ["id"], [], 5)) == 6  # max_rows + 1
    columns, rows = r.run_select(
        f"SELECT region, COUNT(*) FROM `{mysql_db.name}`.`orders` GROUP BY region", 10
    )
    assert columns == ["region", "COUNT(*)"] and sorted(rows) == [("north", 25), ("south", 25)]
    with pytest.raises(CapabilityConflict, match="permission_denied"):
        r.run_select(f"INSERT INTO `{mysql_db.name}`.`regions` VALUES ('x','y')", 10)
    with mysql_db.admin.connect(mysql_db.name) as c, c.cursor() as cur:
        cur.execute("SELECT COUNT(*) FROM regions")
        assert cur.fetchone()[0] == 2
    heavy = ", ".join(f"`{mysql_db.name}`.orders o{i}" for i in range(5))
    with pytest.raises(CapabilityConflict, match="timeout"):
        r.run_select(
            f"SELECT MAX(MD5(CONCAT(o0.id, o1.id, o2.id, o3.id, o4.id))) FROM {heavy}", 10, 1000
        )


def mysql_dataset(
    syncing: SimpleNamespace,
    db: SimpleNamespace,
    relation: str,
    fields: list[dict[str, Any]],
    key: list[str],
) -> Any:
    with psycopg.connect(syncing.stack.meta) as c:
        c.execute(UP170)
    dataset = create_dataset(syncing.stack)
    syncing.stack.repository.save_draft(
        dataset.id,
        0,
        DatasetDefinition.model_validate({"fields": fields, "primary_key": key}),
        syncing.stack.actor,
    )
    syncing.stack.repository.confirm(dataset.id, 1)
    with psycopg.connect(syncing.stack.meta) as c:
        c.execute(
            "UPDATE platform_dataset.datasets SET kind = 'mysql_relation', locator = %s WHERE id = %s",
            (psycopg.types.json.Jsonb({"schema": db.name, "relation": relation}), dataset.id),
        )
    syncing.readers["override"] = reader(db)
    return SimpleNamespace(**{**syncing.__dict__, "dataset": dataset})


@needs_mysql
def test_full_incremental_and_reconcile_sync_from_mysql(
    syncing: SimpleNamespace, mysql_db: SimpleNamespace
) -> None:
    fields = [
        {"source_name": "id", "label": "编号", "type": "integer"}, {"source_name": "region", "label": "区域", "type": "text"}, {"source_name": "amount", "label": "金额", "type": "decimal"},
        {"source_name": "created_at", "label": "创建", "type": "datetime"}, {"source_name": "status", "label": "状态", "type": "enum", "enum_values": ["new", "paid"]},
        {"source_name": "flag", "label": "标记", "type": "boolean"}, {"source_name": "big", "label": "大数", "type": "decimal"}, {"source_name": "meta", "label": "扩展", "type": "text"},
    ]  # fmt: skip
    s = mysql_dataset(syncing, mysql_db, "orders", fields, ["id"])
    config(s, mode="full", weekly_reconcile=True)
    done = run(s)
    assert (
        done["state"] == "completed"
        and (done["rows_read"], done["rows_written"]) == (50, 50)
        and target(s) == 50
    )
    assert (
        target(s, "sum(c_amount)") == sum(i * 1.5 for i in range(1, 51))
        and target(s, "count(*)", " WHERE c_flag") == 25
    )
    assert (
        str(target(s, "c_big", " WHERE c_id = 1")) == str(2**63 + 1)
        and target(s, "c_status", " WHERE c_id = 3") == "paid"
    )
    config(
        s, mode="incremental", cursor_field="created_at", lookback_seconds=0, weekly_reconcile=True
    )
    with mysql_db.admin.connect(mysql_db.name) as c, c.cursor() as cur:
        cur.execute(
            "UPDATE orders SET amount = amount + 1000, created_at = '2027-01-01 00:00:00' WHERE id <= 3"
        )
        cur.execute(
            "INSERT INTO orders (id, region, amount, created_at, status) VALUES (51, 'north', 9, '2027-01-02 00:00:00', 'new')"
        )
        cur.execute("DELETE FROM orders WHERE id = 20")
    inc = run(s)
    assert inc["state"] == "completed" and inc["rows_written"] == 4 and target(s) == 51
    assert str(target(s, "c_amount", " WHERE c_id = 1")) == "1001.50"
    rec = run(s, kind="reconcile")
    assert (
        rec["state"] == "completed"
        and target(s, "count(*)", " WHERE _deleted_at IS NULL") == 50
        and target(s, "count(*)", " WHERE c_id = 20 AND _deleted_at IS NOT NULL") == 1
    )


@needs_mysql
def test_a_sync_whose_declared_type_no_longer_matches_is_blocked(
    syncing: SimpleNamespace, mysql_db: SimpleNamespace
) -> None:
    fields = [
        {"source_name": "id", "label": "编号", "type": "integer"},
        {"source_name": "region", "label": "区域", "type": "integer"},
    ]
    s = mysql_dataset(syncing, mysql_db, "orders", fields, ["id"])
    config(s, mode="full")
    failed = run(s)
    assert failed["state"] == "failed" and failed["error_code"] == "schema_type_changed"


@needs_mysql
def test_live_pushdown_runs_transpiled_sql_on_mysql_with_scopes(
    syncing: SimpleNamespace, mysql_db: SimpleNamespace
) -> None:
    r = reader(mysql_db)
    binding_id = uuid.uuid4()

    def make(alias: str, relation: str) -> LiveDataset:
        dataset = SimpleNamespace(
            source_id=uuid.uuid4(),
            binding_id=binding_id,
            kind="mysql_relation",
            locator={"schema": mysql_db.name, "relation": relation},
        )
        return LiveDataset(alias, dataset, definition() if alias == "o" else REGIONS, r)  # type: ignore[arg-type]

    runner = LiveRunner(syncing.writer, SourceGuard())
    defs = {"o": definition(), "g": REGIONS}

    def push(req: Any, rows: Any = None, regions: str = "regions") -> Any:
        live = {"o": make("o", "orders"), "g": make("g", regions)}
        return runner.run_pushdown(
            MODEL, req, live, defs, {"o", "g"}, rows or {}, None, None, LiveReport(path="pushdown")
        )

    truth = {
        "王经理": sum(i * 1.5 for i in range(2, 51, 2)),
        "李经理": sum(i * 1.5 for i in range(1, 51, 2)),
    }
    outcome = push(request())
    assert {k: float(v) for k, v in outcome.rows} == truth and outcome.columns == [
        "qa__g_manager",
        "total",
    ]
    assert {k: float(v) for k, v in push(request(), {"g": {"manager": ["王经理"]}}).rows} == {
        "王经理": truth["王经理"]
    }
    assert {
        k: float(v)
        for k, v in push(request(filters=(QueryFilter("o.region", "eq", "south"),))).rows
    } == {"李经理": truth["李经理"]}
    with mysql_db.admin.connect(mysql_db.name) as c, c.cursor() as cur:
        cur.execute(
            "SELECT COUNT(*) FROM information_schema.tables WHERE table_schema = %s",
            (mysql_db.name,),
        )
        assert cur.fetchone()[0] == 5  # nothing was created in the source
    with pytest.raises(Exception, match="live_|key|unique|source"):
        push(request(), regions="regions_dup")


@needs_mysql
def test_reading_the_structure_of_a_table_with_empty_text_values_builds_a_valid_draft(
    stack: SimpleNamespace, mysql_db: SimpleNamespace
) -> None:
    """Live regression: a low-cardinality text column holding '' made the suggested enum invalid and the job failed."""
    from test_datasets import queue, worker

    with mysql_db.admin.connect(mysql_db.name) as c, c.cursor() as cur:
        cur.execute("ALTER TABLE orders ADD COLUMN remark TEXT")
        cur.execute("UPDATE orders SET remark = IF(id % 7 = 0, '加急', '')")
    with psycopg.connect(stack.meta) as c:
        c.execute(UP170)
    dataset = create_dataset(stack)
    with psycopg.connect(stack.meta) as c:
        c.execute(
            "UPDATE platform_dataset.datasets SET kind = 'mysql_relation', locator = %s WHERE id = %s",
            (psycopg.types.json.Jsonb({"schema": mysql_db.name, "relation": "orders"}), dataset.id),
        )
    from agent_platform_api.datasets.worker import DatasetWorker

    job = queue(stack, "read_structure", dataset)
    DatasetWorker(
        stack.repository, None, heartbeat_seconds=0.2, reader=lambda reference: reader(mysql_db)
    ).run_once(1)
    done = stack.repository.job(job.id)
    assert done.state == "completed", done.error_code
    draft = stack.repository.draft_definition(dataset.id)
    by = {f.source_name: f for f in draft.fields}
    assert (
        by["remark"].type == "text"
        and by["status"].type == "enum"
        and by["status"].enum_values == ("new", "paid")
    )
    assert draft.time_field == "created_at" and draft.primary_key == ("id",)


def test_an_invalid_draft_fails_the_job_with_a_safe_description(stack: SimpleNamespace) -> None:
    from agent_platform_api.datasets.domain import DatasetDefinition
    from test_datasets import queue

    dataset = create_dataset(stack)
    job = queue(stack, "read_structure", dataset)
    bad = DatasetDefinition.model_construct()
    from pydantic import ValidationError

    try:
        DatasetDefinition.model_validate(
            {"fields": [{"source_name": "s", "label": "s", "type": "enum", "enum_values": [""]}]}
        )
    except ValidationError as error:
        from agent_platform_api.datasets.worker import safe_failure

        code, detail = safe_failure(error)
    _ = bad
    stack.repository.fail(job.id, code, detail)
    failed = stack.repository.job(job.id)
    assert failed.state == "failed" and failed.error_code == "definition_invalid"
    assert failed.validation_errors and failed.validation_errors[0]["path"] == "fields.0"
