# ruff: noqa: E501, F811
"""REST sources: auth kinds, POST body, offset / cursor / total paging, completeness, error codes."""

from __future__ import annotations

import base64
import json
import threading
import time
import uuid
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from pydantic import ValidationError
from test_dataset_sync import config, run, syncing, target  # noqa: F401
from test_datasets import create_dataset, stack  # noqa: F401

from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.datasets.domain import DatasetDefinition
from agent_platform_api.datasets.rest_plan import rest_plan
from agent_platform_api.integrations.configuration import RestBinding
from agent_platform_api.integrations.credentials import CredentialMaterial, CredentialUnavailable
from agent_platform_api.integrations.rest_rows import RestPlan, RestRowReader, TokenBucket

ROWS = [{"id": i, "name": f"n{i}", "meta": {"v": i}} for i in range(1, 251)]


class Server:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.cap = 1000
        self.total: int | None = None
        self.ignore_paging = False
        self.sleep = 0.0
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args: Any) -> None:
                return

            def reply(self, status: int, body: Any, headers: dict[str, str] | None = None) -> None:
                data = body if isinstance(body, bytes) else json.dumps(body).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(data)))
                for key, value in (headers or {}).items():
                    self.send_header(key, value)
                self.end_headers()
                self.wfile.write(data)

            def handle_any(self, method: str) -> None:
                split = urlsplit(self.path)
                query = {k: v[0] for k, v in parse_qs(split.query).items()}
                size = int(self.headers.get("Content-Length", 0))
                body = json.loads(self.rfile.read(size) or b"{}") if size else {}
                outer.calls.append(
                    {
                        "method": method,
                        "path": split.path,
                        "query": query,
                        "body": body,
                        "headers": dict(self.headers),
                    }
                )
                if outer.sleep:
                    time.sleep(outer.sleep)
                auth = self.headers.get("Authorization", "")
                if split.path == "/bearer" and auth != "Bearer tok":
                    return self.reply(401, {})
                if split.path == "/keyh" and self.headers.get("X-Key") != "k1":
                    return self.reply(401, {})
                if split.path == "/keyq" and query.get("api_key") != "k1":
                    return self.reply(401, {})
                if split.path == "/basic" and auth != "Basic " + base64.b64encode(b"u:p").decode():
                    return self.reply(401, {})
                if split.path.startswith("/err/"):
                    code = int(split.path.rsplit("/", 1)[1])
                    return self.reply(code, {}, {"Retry-After": "0"} if code == 429 else None)
                if split.path == "/html":
                    return self.reply(200, b"<html>")
                if split.path == "/cursor":
                    start = int(query.get("cursor", 0))
                    limit = min(int(query.get("limit", 50)), outer.cap)
                    chunk = ROWS[start : start + limit]
                    return self.reply(
                        200,
                        {
                            "data": chunk,
                            "next": start + limit if start + limit < len(ROWS) else None,
                        },
                    )
                if split.path == "/offset":
                    start = int(query.get("offset", body.get("offset", 0)))
                    limit = min(int(query.get("limit", body.get("limit", 50))), outer.cap)
                    payload: dict[str, Any] = {"data": ROWS[start : start + limit]}
                    if outer.total is not None:
                        payload["meta"] = {"total": outer.total}
                    return self.reply(200, payload)
                number = 1 if outer.ignore_paging else int(query.get("page", body.get("page", 1)))
                size_value = min(int(query.get("size", body.get("size", 100))), outer.cap)
                payload = {"data": ROWS[(number - 1) * size_value : number * size_value]}
                if outer.total is not None:
                    payload["meta"] = {"total": outer.total}
                return self.reply(200, payload)

            def do_GET(self) -> None:  # noqa: N802
                self.handle_any("GET")

            def do_POST(self) -> None:  # noqa: N802
                self.handle_any("POST")

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def api() -> Iterator[Server]:
    server = Server()
    yield server
    server.server.shutdown()


class Secret:
    def __init__(self, **values: str) -> None:
        self.values = values

    def resolve(self, ref: uuid.UUID, environment: str) -> CredentialMaterial:
        if not self.values:
            raise CredentialUnavailable()
        return CredentialMaterial(**self.values)


def binding(api: Server, **extra: Any) -> RestBinding:
    return RestBinding(
        id=uuid.uuid4(),
        revision=1,
        source_id=uuid.uuid4(),
        environment="TEST",
        origin=f"http://127.0.0.1:{api.port}",
        approved_addresses=("127.0.0.1",),
        **{"path": "/page", **extra},
    )


def reader(api: Server, secret: Any = None, **extra: Any) -> RestRowReader:
    return RestRowReader(binding(api, **extra), secret, rate=1000)


def rows(r: RestRowReader, path: str = "/page", **kw: Any) -> list[tuple[Any, ...]]:
    kw.setdefault("page_size", 100)
    return [
        row
        for batch in r.read_pages(path, {}, kw.pop("list_path", "data"), ["id", "meta.v"], **kw)
        for row in batch
    ]


# -- paging -----------------------------------------------------------------------------------
def test_a_server_that_caps_the_page_size_is_still_read_to_the_end(api: Server) -> None:
    api.cap = 30
    result = rows(reader(api), page_param="page", page_size_param="size")
    assert len(result) == 250 and result[-1] == (250, 250)
    assert [c["query"]["page"] for c in api.calls][-2:] == ["9", "10"]  # the empty page ends it


def test_offset_and_cursor_paging_read_everything(api: Server) -> None:
    offset = rows(
        reader(api),
        "/offset",
        plan=RestPlan(pagination="offset", offset_param="offset", limit_param="limit"),
        page_size=60,
    )
    assert len(offset) == 250
    api.calls.clear()
    cursor = rows(
        reader(api),
        "/cursor",
        plan=RestPlan(
            pagination="cursor", cursor_param="cursor", limit_param="limit", cursor_path="next"
        ),
        page_size=100,
    )
    assert (
        len(cursor) == 250 and len(api.calls) == 3
    )  # no extra request after a missing next cursor
    assert [c["query"].get("cursor") for c in api.calls] == [None, "100", "200"]


def test_a_declared_total_ends_paging_and_a_shortfall_fails_with_its_own_code(api: Server) -> None:
    api.total = 250
    assert (
        len(
            rows(
                reader(api),
                "/offset",
                plan=RestPlan(
                    pagination="offset",
                    offset_param="offset",
                    limit_param="limit",
                    total_path="meta.total",
                ),
                page_size=125,
            )
        )
        == 250
    )
    assert len(api.calls) == 2  # the total was reached: no request for an empty page
    api.total = 400
    with pytest.raises(CapabilityConflict, match="source_incomplete"):
        rows(
            reader(api),
            "/offset",
            plan=RestPlan(
                pagination="offset",
                offset_param="offset",
                limit_param="limit",
                total_path="meta.total",
            ),
            page_size=100,
        )


def test_a_server_that_ignores_paging_is_not_read_forever(api: Server) -> None:
    api.ignore_paging = True
    with pytest.raises(CapabilityConflict, match="pagination_stuck"):
        rows(reader(api), page_param="page", page_size_param="size", page_size=50)


def test_pagination_none_reads_once(api: Server) -> None:
    assert (
        len(rows(reader(api), plan=RestPlan(pagination="none"))) == 100 and len(api.calls) == 1
    )  # the server's default page


# -- auth -------------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("path", "extra", "secret"),
    [
        ("/bearer", {"authentication": "bearer"}, {"bearer_token": "tok"}),
        (
            "/keyh",
            {"authentication": "api_key", "api_key_in": "header", "api_key_name": "X-Key"},
            {"api_key": "k1"},
        ),
        (
            "/keyq",
            {"authentication": "api_key", "api_key_in": "query", "api_key_name": "api_key"},
            {"api_key": "k1"},
        ),
        ("/basic", {"authentication": "basic"}, {"basic_username": "u", "basic_password": "p"}),
    ],
)
def test_every_authentication_kind_reaches_the_server_and_a_wrong_secret_is_a_401(
    api: Server, path: str, extra: dict[str, Any], secret: dict[str, str]
) -> None:
    extra = {**extra, "credential_ref": uuid.uuid4()}
    assert (
        len(rows(reader(api, Secret(**secret), **extra), path, plan=RestPlan(pagination="none")))
        == 100
    )
    wrong = {k: v + "x" for k, v in secret.items()}
    with pytest.raises(CapabilityConflict, match="http_401"):
        rows(reader(api, Secret(**wrong), **extra), path, plan=RestPlan(pagination="none"))
    with pytest.raises(CapabilityConflict, match="credential_unavailable"):
        rows(reader(api, Secret(), **extra), path, plan=RestPlan(pagination="none"))


def test_binding_validation_for_the_new_auth_fields(api: Server) -> None:
    with pytest.raises(ValidationError):
        binding(api, api_key_name="X-Key")  # a key name belongs to API key authentication
    assert binding(api, authentication="api_key", credential_ref=uuid.uuid4()).api_key_name is None
    with pytest.raises(ValidationError):
        binding(api, authentication="basic")  # no credential
    with pytest.raises(ValidationError):
        binding(api, timeout_seconds=4)
    with pytest.raises(ValidationError):
        binding(api, timeout_seconds=121)
    assert (
        binding(api, timeout_seconds=120).timeout_seconds == 120
        and binding(api).timeout_seconds == 30
    )


# -- POST -------------------------------------------------------------------------------------
def test_post_sends_the_body_template_with_body_parameters_and_query_parameters(
    api: Server,
) -> None:
    plan = RestPlan(
        method="POST",
        pagination="page_number",
        page_param="page",
        page_size_param="size",
        body_params=frozenset({"page", "size"}),
        body_template={"filter": {"status": "open"}},
    )
    result = rows(reader(api), plan=plan, page_size=100)
    assert len(result) == 250
    first = api.calls[0]
    assert (
        first["method"] == "POST"
        and first["body"] == {"filter": {"status": "open"}, "page": 1, "size": 100}
        and first["query"] == {}
    )
    assert first["headers"]["Content-Type"] == "application/json"
    api.calls.clear()
    mixed = RestPlan(
        method="POST",
        pagination="page_number",
        page_param="page",
        page_size_param="size",
        body_params=frozenset({"size"}),
        body_template={},
    )
    rows(reader(api), plan=mixed, page_size=125)
    assert api.calls[0]["query"] == {"page": "1"} and api.calls[0]["body"] == {"size": 125}


# -- error codes ------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "http_401"),
        (403, "http_403"),
        (404, "http_404"),
        (400, "http_4xx"),
        (422, "http_4xx"),
        (500, "http_5xx"),
        (502, "http_5xx"),
    ],
)
def test_http_statuses_have_their_own_codes(api: Server, status: int, code: str) -> None:
    with pytest.raises(CapabilityConflict, match=code):
        rows(reader(api), f"/err/{status}", plan=RestPlan(pagination="none"))


def test_rate_limit_invalid_body_network_and_tls_codes(api: Server) -> None:
    quick = RestRowReader(binding(api), None, rate=1000, sleep=lambda _s: None)
    with pytest.raises(CapabilityConflict, match="rate_limited"):
        list(quick.read_pages("/err/429", {}, "data", ["id"], plan=RestPlan(pagination="none")))
    with pytest.raises(CapabilityConflict, match="invalid_response"):
        rows(reader(api), "/html", plan=RestPlan(pagination="none"))
    with pytest.raises(CapabilityConflict, match="invalid_response"):
        rows(reader(api), plan=RestPlan(pagination="none"), list_path="nothing")
    gone = RestBinding(
        id=uuid.uuid4(),
        revision=1,
        source_id=uuid.uuid4(),
        environment="TEST",
        origin="http://127.0.0.1:9",
        path="/x",
        approved_addresses=("127.0.0.1",),
    )
    with pytest.raises(CapabilityConflict, match="network_unreachable"):
        rows(RestRowReader(gone, None, rate=1000), plan=RestPlan(pagination="none"))
    tls = RestBinding.model_construct(
        **{**binding(api).model_dump(), "origin": f"https://127.0.0.1:{api.port}"}
    )
    with pytest.raises(CapabilityConflict, match="tls_failed"):
        rows(RestRowReader(tls, None, rate=1000), plan=RestPlan(pagination="none"))


def test_a_slow_server_hits_the_binding_timeout(api: Server) -> None:
    api.sleep = 6.0
    started = time.monotonic()
    with pytest.raises(CapabilityConflict, match="timeout"):
        rows(reader(api, timeout_seconds=5), plan=RestPlan(pagination="none"))
    assert 4.5 < time.monotonic() - started < 9


# -- dataset description and plan -------------------------------------------------------------
def test_the_description_validates_paging_modes_and_maps_to_a_plan() -> None:
    base = {"fields": [{"source_name": "id", "label": "编号", "type": "integer"}]}
    with pytest.raises(ValidationError):
        DatasetDefinition.model_validate({**base, "rest": {"pagination": "cursor", "params": []}})
    with pytest.raises(ValidationError):
        DatasetDefinition.model_validate({**base, "rest": {"pagination": "offset", "params": []}})
    full = DatasetDefinition.model_validate(
        {
            **base,
            "rest": {
                "pagination": "cursor",
                "cursor_path": "meta.next",
                "total_path": "meta.total",
                "list_path": "data",
                "body": {"q": 1},
                "params": [
                    {"name": "cursor", "in": "body", "purpose": "cursor"},
                    {"name": "limit", "in": "query", "purpose": "limit"},
                ],
            },
        }
    )
    plan = rest_plan(full, {"method": "POST", "path": "/x"})
    assert (
        plan.method,
        plan.pagination,
        plan.cursor_param,
        plan.cursor_path,
        plan.total_path,
        plan.limit_param,
    ) == ("POST", "cursor", "cursor", "meta.next", "meta.total", "limit")
    assert plan.body_params == {"cursor"} and plan.body_template == {"q": 1}
    plain = DatasetDefinition.model_validate(
        {**base, "rest": {"params": [{"name": "page", "purpose": "page"}]}}
    )
    assert (
        rest_plan(plain, {}).pagination == "page_number"
        and rest_plan(DatasetDefinition.model_validate(base), {}).pagination == "none"
    )
    assert (
        "pagination" not in plain.model_dump(mode="json")["rest"]
    )  # the default stays out of stored definitions


# -- through the sync engine ------------------------------------------------------------------
def rest_sync(
    syncing: SimpleNamespace, api: Server, params: list[dict[str, Any]], path: str, **rest: Any
) -> SimpleNamespace:
    dataset = create_dataset(syncing.stack, "rest_endpoint")
    fields = [
        {"source_name": "id", "label": "编号", "type": "integer"},
        {"source_name": "name", "label": "名称", "type": "text"},
    ]
    syncing.stack.repository.save_draft(
        dataset.id,
        0,
        DatasetDefinition.model_validate(
            {
                "fields": fields,
                "primary_key": ["id"],
                "rest": {"params": params, "list_path": "data", **rest},
            }
        ),
        syncing.stack.actor,
    )
    syncing.stack.repository.confirm(dataset.id, 1)
    import psycopg

    with psycopg.connect(syncing.stack.meta) as c:
        c.execute(
            "UPDATE platform_dataset.datasets SET locator=%s WHERE id=%s",
            (psycopg.types.json.Jsonb({"method": "GET", "path": path}), dataset.id),
        )
    syncing.readers["override"] = (
        reader(api, path=path) if False else RestRowReader(binding(api, path=path), None, rate=1000)
    )
    return SimpleNamespace(**{**syncing.__dict__, "dataset": dataset})


def test_a_capped_api_syncs_every_row_and_a_total_shortfall_fails_the_run(
    syncing: SimpleNamespace, api: Server
) -> None:
    api.cap = 30
    params = [
        {"name": "page", "in": "query", "purpose": "page"},
        {"name": "size", "in": "query", "purpose": "page_size"},
    ]
    r = rest_sync(syncing, api, params, "/page")
    config(r, page_size=100, requests_per_second=10)
    done = run(r)
    assert (
        done["state"] == "completed"
        and (done["rows_read"], done["rows_written"]) == (250, 250)
        and target(r) == 250
    )
    api.total = 400
    r2 = rest_sync(syncing, api, params, "/page", total_path="meta.total")
    config(r2, page_size=100, requests_per_second=10)
    failed = run(r2)
    assert failed["state"] == "failed" and failed["error_code"] == "source_incomplete"


_ = TokenBucket


# -- Swagger 2 -------------------------------------------------------------------------------
SWAGGER2 = {
    "swagger": "2.0",
    "info": {"title": "Orders", "version": "1"},
    "host": "api.example.test:8443",
    "basePath": "/v2/",
    "schemes": ["https"],
    "paths": {
        "/orders": {
            "parameters": [{"$ref": "#/parameters/PageSize"}],
            "get": {
                "operationId": "listOrders",
                "summary": "订单",
                "parameters": [
                    {"name": "page", "in": "query", "type": "integer", "required": False},
                    {"name": "body", "in": "body", "schema": {"type": "object"}},
                ],
                "responses": {
                    "200": {
                        "description": "ok",
                        "schema": {
                            "type": "object",
                            "properties": {
                                "data": {"type": "array", "items": {"$ref": "#/definitions/Order"}}
                            },
                        },
                    }
                },
            },
        }
    },
    "parameters": {"PageSize": {"name": "page_size", "in": "query", "type": "integer"}},
    "definitions": {
        "Order": {
            "type": "object",
            "properties": {
                "id": {"type": "integer"},
                "buyer": {"type": "object", "properties": {"name": {"type": "string"}}},
                "paid_at": {"type": "string", "format": "date-time"},
            },
        }
    },
}


def test_a_swagger_2_document_imports_like_openapi_3() -> None:
    from agent_platform_api.datasets.openapi import describe_endpoint, list_get_endpoints

    assert list_get_endpoints(SWAGGER2) == [{"path": "/orders", "summary": "订单"}]
    described = describe_endpoint(SWAGGER2)
    assert described["servers"] == ["https://api.example.test:8443/v2"]
    assert {p["name"]: p["purpose"] for p in described["params"]} == {
        "page": "page",
        "page_size": "page_size",
    }
    (candidate,) = described["list_candidates"]
    assert candidate["list_path"] == "data" and {
        f["source_name"]: f["type"] for f in candidate["fields"]
    } == {"id": "integer", "buyer.name": "text", "paid_at": "datetime"}
    with pytest.raises(Exception, match="unsupported_api_document"):
        list_get_endpoints({"swagger": "1.2", "paths": {"/x": {}}})


def test_an_api_key_credential_can_carry_its_own_name_and_place(api: Server) -> None:
    carried = Secret(api_key="k1", api_key_name="X-Key", api_key_in="header")
    ref = uuid.uuid4()
    assert (
        len(
            rows(
                reader(api, carried, authentication="api_key", credential_ref=ref),
                "/keyh",
                plan=RestPlan(pagination="none"),
            )
        )
        == 100
    )
    in_query = Secret(api_key="k1", api_key_name="api_key", api_key_in="query")
    assert (
        len(
            rows(
                reader(api, in_query, authentication="api_key", credential_ref=ref),
                "/keyq",
                plan=RestPlan(pagination="none"),
            )
        )
        == 100
    )
    # the binding's own name wins over the credential's
    assert (
        len(
            rows(
                reader(
                    api,
                    Secret(api_key="k1", api_key_name="Other", api_key_in="query"),
                    authentication="api_key",
                    api_key_name="X-Key",
                    api_key_in="header",
                    credential_ref=ref,
                ),
                "/keyh",
                plan=RestPlan(pagination="none"),
            )
        )
        == 100
    )
    with pytest.raises(CapabilityConflict, match="credential_unavailable"):  # no name anywhere
        rows(
            reader(api, Secret(api_key="k1"), authentication="api_key", credential_ref=ref),
            "/keyh",
            plan=RestPlan(pagination="none"),
        )


def test_plain_http_is_allowed_only_when_every_pinned_address_is_loopback_or_private() -> None:
    def make(origin: str, *addresses: str) -> RestBinding:
        return RestBinding(
            id=uuid.uuid4(),
            revision=1,
            source_id=uuid.uuid4(),
            environment="TEST",
            origin=origin,
            path="/x",
            approved_addresses=addresses,
        )

    for ok in (("127.0.0.1",), ("10.1.2.3",), ("172.18.0.5",), ("192.168.1.9", "10.0.0.2")):
        assert make("http://abp-test-rest:18777", *ok).origin.startswith("http://")
    for bad in (("8.8.8.8",), ("10.0.0.1", "203.0.113.9"), ("172.32.0.1",)):
        with pytest.raises(ValidationError, match="TLS required"):
            make("http://api.example.test", *bad)
    assert make("https://api.example.test", "8.8.8.8").origin.startswith("https://")
