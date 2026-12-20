# ruff: noqa: E501
"""Platform data tables answering as 问数 datasets (CR-DATA-SPACES-20261221 phase 3): revisions,
a completed duplicate-free sync, and the analytics copy refreshed after each change."""

from __future__ import annotations

import uuid
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import psycopg
import pytest
from test_analytics_postgres import ADMIN
from test_data_spaces import FIELDS, STUBS, UP
from test_datasets import drop_database, new_database

from agent_platform_api.data_spaces.dataqa_bridge import TableCopy, TableDatasets, TableSync, dataset_definition
from agent_platform_api.data_spaces.domain import FieldInput
from agent_platform_api.data_spaces.service import DataSpaceService
from agent_platform_api.data_spaces.store import DataSpaceStore
from agent_platform_api.datasets.domain import DatasetError

MANAGES_TENANCY = True
pytestmark = [pytest.mark.integration, pytest.mark.skipif(ADMIN is None, reason="test DB required")]
ROOT = Path(__file__).resolve().parents[3]
STORAGE = (ROOT / "migrations/analytics/0004_external_storage.up.sql").read_text()


class NoDatasets:
    def get(self, dataset_id: uuid.UUID) -> Any:
        raise DatasetError("dataset_not_found", 404)

    def revisions(self, dataset_id: uuid.UUID) -> tuple[Any, ...]:
        return ()

    def latest_job(self, dataset_id: uuid.UUID, kind: str) -> Any:
        return "base-job"

    def list_all(self) -> tuple[Any, ...]:
        return ("base",)


class NoRuns:
    def latest_completed_run(self, dataset_id: uuid.UUID) -> Any:
        return None


@pytest.fixture
def lab() -> Iterator[SimpleNamespace]:
    name, dsn = new_database("dspace_qa")
    aname, adsn = new_database("dspace_qa_an")
    try:
        tenant, owner = uuid.uuid4(), uuid.uuid4()
        with psycopg.connect(dsn) as c:
            c.execute(STUBS)
            c.execute(UP)
            c.execute("INSERT INTO platform_organization.organizations VALUES (%s)", (tenant,))
        with psycopg.connect(adsn) as c:
            c.execute("CREATE SCHEMA analytics")
            c.execute(STORAGE)
        store = DataSpaceStore(dsn)
        copy = TableCopy(store, adsn)

        class Allow:
            def require(self, *_a: Any) -> None:
                return None

        service = DataSpaceService(store, Allow(), on_change=copy)
        yield SimpleNamespace(dsn=dsn, adsn=adsn, store=store, service=service, copy=copy, tenant=tenant, owner=owner)
    finally:
        drop_database(name)
        drop_database(aname)


def test_table_fields_become_a_synced_dataset_definition() -> None:
    from agent_platform_api.data_spaces.domain import definition_from

    definition = definition_from([*FIELDS, FieldInput(label="更新时间", type="datetime")], ["供应商"])
    converted = dataset_definition(definition)
    assert [f.source_name for f in converted.fields] == ["f1", "f2", "f3", "f4", "f5", "f6"]
    assert converted.primary_key == ("f1",) and converted.time_field == "f5" and converted.fetch_mode == "synced"
    assert {f.label: f.role for f in converted.fields}["单价"] == "measure"
    assert converted.fields[1].enum_values == ("服务器", "网络设备", "办公用品")


def test_data_tables_answer_as_datasets_and_their_copy_follows_every_change(lab: SimpleNamespace) -> None:
    space = lab.service.create_space("采购资料", "", lab.owner, lab.tenant)
    table = lab.service.create_table(uuid.UUID(space["id"]), "供应目录", "", FIELDS, ["供应商"], lab.owner)
    tid = uuid.UUID(table["id"])
    lab.service.add_row(tid, {"供应商": "华信", "品类": "服务器", "单价": 52000, "资质到期": "2027-06-30"}, lab.owner)
    row = lab.service.add_row(tid, {"供应商": "联创", "品类": "网络设备", "单价": 8800}, lab.owner)
    with psycopg.connect(lab.adsn) as c:
        schema, name, columns = c.execute("SELECT schema_name, table_name, columns FROM analytics.ext_tables WHERE dataset_id=%s", (tid,)).fetchone()
        price, until = columns["f3"]["column"], columns["f5"]["column"]
        stored = c.execute(f'SELECT {price}, {until} FROM {schema}.{name} ORDER BY {price}').fetchall()  # noqa: S608
    assert [(float(p), str(u) if u else None) for p, u in stored] == [(8800.0, None), (52000.0, "2027-06-30")]
    lab.service.update_row(tid, uuid.UUID(row["id"]), row["version"], None, "inactive", lab.owner)
    with psycopg.connect(lab.adsn) as c:
        assert c.execute(f"SELECT count(*) FROM {schema}.{name}").fetchone() == (1,)  # noqa: S608
    datasets = TableDatasets(NoDatasets(), lab.store)
    found = datasets.get(tid)
    assert found.name == "供应目录" and found.kind == "data_table" and found.current_revision == 1
    revisions = datasets.revisions(tid)
    assert [r.revision for r in revisions] == [1] and revisions[0].state == "confirmed"
    assert revisions[0].definition.primary_key == ("f1",)
    assert datasets.latest_job(tid, "read_structure") is None and datasets.list_all() == ("base",)
    with pytest.raises(DatasetError):
        datasets.get(uuid.uuid4())
    run = TableSync(NoRuns(), lab.store).latest_completed_run(tid)
    assert run is not None and run["schema_check"]["key_check"]["duplicates"] == 0
    assert TableSync(NoRuns(), lab.store).latest_completed_run(uuid.uuid4()) is None
    fields = [{"key": f["key"], "label": f["label"]} for f in table["fields"]] + [{"label": "联系人", "type": "text"}]
    lab.service.update_table(tid, 1, "供应目录", "", fields, ["供应商"], lab.owner)
    assert [r.revision for r in datasets.revisions(tid)] == [1, 2]
    with psycopg.connect(lab.adsn) as c:
        columns = c.execute("SELECT columns FROM analytics.ext_tables WHERE dataset_id=%s", (tid,)).fetchone()[0]
    assert "f6" in columns
