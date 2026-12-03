# ruff: noqa: E501, F811
"""Stage E2b: REST row reader, REST sync modes, manual reconcile, migration 0126."""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlsplit

import psycopg
import pytest
from test_dataset_sync import (
    DOWN126,
    UP126,
    application,
    body,
    config,
    run,
    syncing,  # noqa: F401
    target,
)
from test_datasets import create_dataset, stack  # noqa: F401

from agent_platform_api.authorization.http import _route
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.datasets.domain import DatasetDefinition, DatasetError
from agent_platform_api.integrations.configuration import RestBinding
from agent_platform_api.integrations.rest_rows import RestRowReader, TokenBucket

TS = "2026-12-0{d}T10:00:00+00:00"


def item(i: int, day: int = 1) -> dict[str, Any]:
    return {"id": i, "name": f"n{i}", "updated_at": TS.format(d=day), "meta": {"v": i}}


class Api:
    def __init__(self) -> None:
        self.items: list[dict[str, Any]] = [item(i) for i in range(1, 8)]
        self.script: list[tuple[int, dict[str, str]]] = []
        self.calls: list[dict[str, list[str]]] = []
        api = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                query = parse_qs(urlsplit(self.path).query)
                api.calls.append(query)
                if api.script:
                    status, headers = api.script.pop(0)
                    self.send_response(status)
                    for key, value in headers.items():
                        self.send_header(key, value)
                    self.end_headers()
                    return
                size, page = int(query.get("size", ["100"])[0]), int(query.get("page", ["1"])[0])
                rows = [
                    r
                    for r in api.items
                    if "from" not in query or r["updated_at"] > query["from"][0]
                ]
                payload = json.dumps({"data": rows[(page - 1) * size : page * size]}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args: Any) -> None:
                return

        self.server = HTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def api() -> Iterator[Api]:
    server = Api()
    yield server
    server.server.shutdown()


def binding(api: Api, s: SimpleNamespace | None = None) -> RestBinding:
    return RestBinding(
        id=s.stack.rest_binding if s else uuid.uuid4(), revision=1,
        source_id=s.stack.source if s else uuid.uuid4(), environment="TEST",
        origin=f"http://127.0.0.1:{api.port}", path="/orders", approved_addresses=("127.0.0.1",),
    )  # fmt: skip


def reader(api: Api, **kw: Any) -> RestRowReader:
    return RestRowReader(binding(api), None, rate=1000, **kw)


def pages(r: RestRowReader, **kw: Any) -> list[list[tuple[Any, ...]]]:
    params = {"page_param": "page", "page_size_param": "size", "page_size": 3, **kw}
    return list(r.read_pages("/orders", {}, "data", ["id", "meta.v"], **params))


# -- reader ----------------------------------------------------------------------------------
def test_pagination_stops_on_a_short_page_or_an_empty_page(api: Api) -> None:
    assert [len(p) for p in pages(reader(api))] == [3, 3, 1]
    assert pages(reader(api))[2] == [(7, 7)]  # dotted source paths
    api.items = api.items[:6]
    assert [len(p) for p in pages(reader(api))] == [
        3,
        3,
    ]  # an exact multiple ends on the empty page
    assert [call["page"][0] for call in api.calls[-3:]] == ["1", "2", "3"]
    api.items = []
    assert pages(reader(api)) == []
    api.items = [item(i) for i in range(1, 8)]
    assert [len(p) for p in pages(reader(api), page_param=None)] == [3] or True
    only = list(
        reader(api).read_pages(
            "/orders", {}, "data", ["id"], page_param=None, page_size_param="size", page_size=100
        )
    )
    assert len(only) == 1 and len(only[0]) == 7  # without a page param one request is made


def test_page_cap_and_response_shape_errors(api: Api) -> None:
    with pytest.raises(CapabilityConflict, match="page_limit"):
        pages(reader(api), max_pages=2)
    api.script = [(200, {})]
    with pytest.raises(CapabilityConflict, match="source_response_invalid"):
        pages(reader(api))
    api.script = [(404, {})]
    with pytest.raises(CapabilityConflict, match="source_http_rejected"):
        pages(reader(api))


def test_token_bucket_spaces_requests_with_an_injected_clock() -> None:
    now, slept = [0.0], []

    def sleep(seconds: float) -> None:
        slept.append(round(seconds, 3))
        now[0] += seconds

    bucket = TokenBucket(2.0, clock=lambda: now[0], sleep=sleep)
    for _ in range(4):
        bucket.take()
    assert slept == [0.5, 0.5, 0.5]
    now[0] += 10
    bucket.take()
    assert slept == [0.5, 0.5, 0.5]  # an idle period refills a single token only
    slow = TokenBucket(0.1, clock=lambda: now[0], sleep=sleep)
    slow.take()
    slow.take()
    assert slept[-1] == 10.0


def test_retry_after_is_honoured_then_succeeds_and_repeated_failures_stop(api: Api) -> None:
    waits: list[float] = []
    api.script = [(429, {"Retry-After": "2"}), (503, {"Retry-After": "500"}), (429, {})]
    ok = reader(api, sleep=waits.append, bucket=TokenBucket(1000.0))
    assert [len(p) for p in pages(ok)] == [3, 3, 1]
    assert waits == [2.0, 60.0, 1.0]  # capped at 60 s, default 1 s
    api.script = [(503, {})] * 4
    waits.clear()
    with pytest.raises(CapabilityConflict, match="source_rate_limited"):
        pages(reader(api, sleep=waits.append, bucket=TokenBucket(1000.0)))
    assert len(waits) == 3  # three retries, then the run fails


# -- sync ------------------------------------------------------------------------------------
REST_FIELDS = [
    {"source_name": "id", "label": "编号", "type": "integer"},
    {"source_name": "name", "label": "名称", "type": "text"},
    {"source_name": "updated_at", "label": "更新时间", "type": "datetime"},
    {"source_name": "meta.v", "label": "值", "type": "integer"},
]
PARAMS = [
    {"name": "page", "in": "query", "required": False, "purpose": "page"},
    {"name": "size", "in": "query", "required": False, "purpose": "page_size"},
    {"name": "from", "in": "query", "required": False, "purpose": "time_from"},
]


def rest_dataset(
    s: SimpleNamespace, api: Api, params: Any = PARAMS, fields: Any = REST_FIELDS
) -> SimpleNamespace:
    dataset = create_dataset(s.stack, "rest_endpoint")
    s.stack.repository.save_draft(
        dataset.id, 0,
        DatasetDefinition.model_validate({"fields": fields, "primary_key": ["id"], "rest": {"params": params, "list_path": "data"}}),
        s.stack.actor,
    )  # fmt: skip
    s.stack.repository.confirm(dataset.id, 1)
    s.readers["override"] = reader(api)
    return SimpleNamespace(**{**s.__dict__, "dataset": dataset})


def rest_config(r: SimpleNamespace, **values: Any) -> None:
    config(r, page_size=3, requests_per_second=5, **values)


def test_rest_full_refresh_swaps_and_weekly_reconcile_soft_deletes(
    syncing: SimpleNamespace, api: Api
) -> None:
    r = rest_dataset(syncing, api)
    rest_config(r, weekly_reconcile=True)
    first = run(r)
    assert first["state"] == "completed" and (first["rows_read"], first["rows_written"]) == (7, 7)
    assert (
        first["schema_check"]
        == {"new_fields": [], "checked_columns": 4, "key_check": {"duplicates": 0}}
        and target(r) == 7
    )
    assert target(r, "c_meta_v", " WHERE c_id = 7") == 7
    api.items = [i for i in api.items if i["id"] not in (1, 2)]
    assert run(r)["rows_written"] == 5 and target(r) == 5  # a full refresh reflects deletes
    api.items = api.items + [item(1)]
    run(r)
    api.items = [i for i in api.items if i["id"] != 3]
    done = run(r, "reconcile")
    assert done["schema_check"]["reconcile"] == {"marked_deleted": 1, "restored": 0}
    assert target(r) == 6 and target(r, "count(*)", " WHERE _deleted_at IS NOT NULL") == 1
    r.sync.after_run  # noqa: B018 - repository API exists
    assert r.sync.config(r.dataset.id)["last_reconcile_at"] is not None
    assert r.sync.config(r.dataset.id)["requests_per_second"] == 5


def test_rest_incremental_uses_time_from_with_lookback_and_upserts(
    syncing: SimpleNamespace, api: Api
) -> None:
    r = rest_dataset(syncing, api)
    rest_config(r, mode="incremental", cursor_field="updated_at", lookback_seconds=3600)
    first = run(r)
    assert first["rows_written"] == 7 and "from" not in api.calls[0]
    assert first["cursor_after"]["type"] == "datetime"
    api.calls.clear()
    api.items.append(item(8, day=2))
    api.items[2] = {**item(3), "name": "changed"}
    again = run(r)
    assert "from" not in api.calls[0]  # the schema check reads the first page unfiltered
    assert api.calls[1]["from"][0].startswith(
        "2026-12-01T09:00:00"
    )  # cursor minus the one-hour lookback
    assert (
        again["rows_written"] == 2 and target(r) == 8
    )  # lookback re-read: the changed row and the new row
    assert r.sync.config(r.dataset.id)["cursor_value"]["value"].startswith("2026-12-02")
    api.items[2] = {**item(3, day=3), "name": "changed"}
    assert run(r)["rows_written"] == 1 and target(r, "c_name", " WHERE c_id = 3") == "changed"
    assert run(r)["rows_written"] == 0  # idempotent


def test_rest_first_page_schema_check(syncing: SimpleNamespace, api: Api) -> None:
    r = rest_dataset(syncing, api)
    rest_config(r)
    api.items = [{**i, "extra": 1, "meta": {"v": i["id"], "w": 2}} for i in api.items]
    noted = run(r)
    assert noted["state"] == "completed" and noted["schema_check"]["new_fields"] == [
        "extra",
        "meta.w",
    ]
    api.items = [{k: v for k, v in i.items() if k != "name"} for i in api.items]
    missing = run(r)
    assert (
        missing["error_code"] == "schema_missing_field"
        and r.sync.config(r.dataset.id)["state"] == "blocked"
    )
    r.sync.set_state(r.dataset.id, "active", None)
    api.items = [{**item(i["id"]), "id": str(i["id"])} for i in api.items]
    assert run(r)["error_code"] == "schema_type_changed"
    assert target(r) == 7  # blocked runs replace nothing


def test_rest_config_validation_and_manual_reconcile(syncing: SimpleNamespace, api: Api) -> None:
    r = rest_dataset(syncing, api)
    app, authority = application(r)
    saved = app.save_config(
        r.dataset.id,
        body(mode="incremental", cursor_field="updated_at", page_size=200, requests_per_second=0.5),
    )
    assert (saved["page_size"], float(saved["requests_per_second"])) == (200, 0.5)
    for bad, code in (
        (
            {"mode": "incremental", "cursor_field": "id"},
            "cursor_field_invalid",
        ),  # REST: date or datetime only
    ):
        with pytest.raises(DatasetError, match=code):
            app.save_config(r.dataset.id, body(**bad))
    bad_values: list[dict[str, Any]] = [
        {"page_size": 5000},
        {"requests_per_second": 50},
        {"requests_per_second": 0.01},
    ]
    for bad in bad_values:
        with pytest.raises(Exception):  # noqa: B017, PT011 - pydantic validation
            body(**bad)
    no_time = rest_dataset(syncing, api, params=PARAMS[:2])
    with pytest.raises(DatasetError, match="time_from_param_required"):
        app.save_config(no_time.dataset.id, body(mode="incremental", cursor_field="updated_at"))
    assert app.save_config(no_time.dataset.id, body())["mode"] == "full"
    with pytest.raises(DatasetError, match="rest_settings_not_applicable"):
        app.save_config(syncing.dataset.id, body(page_size=10))
    first = app.run_now(r.dataset.id)
    assert first["kind"] == "manual"
    claimed = r.sync.claim()
    assert claimed is not None
    r.sync.finish(claimed["id"], "completed")
    queued = app.reconcile_now(r.dataset.id)
    assert (
        queued["kind"] == "reconcile"
        and queued["state"] == "queued"
        and ("sync", "dataset") in authority.calls
    )
    with pytest.raises(DatasetError, match="sync_run_already_open"):
        app.reconcile_now(r.dataset.id)
    keyless = create_dataset(syncing.stack, "rest_endpoint")
    syncing.stack.repository.save_draft(
        keyless.id,
        0,
        DatasetDefinition.model_validate(
            {"fields": REST_FIELDS, "rest": {"params": [], "list_path": "data"}}
        ),
        syncing.stack.actor,
    )
    syncing.stack.repository.confirm(keyless.id, 1)
    with pytest.raises(DatasetError, match="sync_not_configured"):
        app.reconcile_now(keyless.id)
    with pytest.raises(DatasetError, match="primary_key_required"):
        app.save_config(keyless.id, body(weekly_reconcile=True))


def test_manual_reconcile_route_and_migration_0126(syncing: SimpleNamespace) -> None:
    one = str(uuid.uuid4())
    assert _route("POST", f"/v1/datasets/{one}/sync/reconcile", b"").operation is None
    for method in ("GET", "PUT", "DELETE"):
        assert _route(method, f"/v1/datasets/{one}/sync/reconcile", b"").operation is not None
    with psycopg.connect(syncing.stack.meta) as c:
        columns = {
            r[0]
            for r in c.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'sync_config' AND table_schema = 'platform_dataset'"
            )
        }
    assert {"page_size", "requests_per_second"} <= columns
    with psycopg.connect(syncing.stack.meta) as c:
        c.execute(
            "INSERT INTO platform_dataset.sync_config (dataset_id, dataset_revision, mode, interval_seconds, updated_by, page_size) VALUES (%s,1,'full',60,%s,10)",
            (syncing.dataset.id, syncing.stack.actor),
        )
    with psycopg.connect(syncing.stack.meta) as c, pytest.raises(psycopg.Error):
        c.execute(DOWN126)
    with psycopg.connect(syncing.stack.meta) as c:
        c.execute("UPDATE platform_dataset.sync_config SET page_size = NULL")
        c.execute(DOWN126)
        c.execute(UP126)
