"""Visitor cookie, eligibility rules and the HTTP boundary (fake service)."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi import FastAPI

from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.visitor import api as visitor_api
from agent_platform_api.visitor.cookie import (
    COOKIE_NAME,
    MAX_AGE_SECONDS,
    VisitorCookies,
    generate_key_file,
    read_key_file,
)
from agent_platform_api.visitor.eligibility import ineligible_reason
from agent_platform_api.visitor.service import LinkUnavailable, NotYourConversation

KEY = bytes(range(32))


def test_cookie_round_trip_tamper_expiry_and_foreign_key() -> None:
    now = [1_000_000]
    cookies = VisitorCookies(KEY, lambda: now[0])
    visitor = uuid4()
    value = cookies.issue(visitor)
    assert cookies.read(value) == visitor
    assert cookies.read(None) is None and cookies.read("") is None and cookies.read("a.b") is None
    head, issued, mac = value.split(".")
    assert cookies.read(f"{uuid4().hex}.{issued}.{mac}") is None
    assert cookies.read(f"{head}.{int(issued) + 1}.{mac}") is None
    assert VisitorCookies(bytes(32), lambda: now[0]).read(value) is None
    now[0] += MAX_AGE_SECONDS + 1
    assert cookies.read(value) is None
    now[0] = 1_000_000 - 10
    assert cookies.read(value) is None  # issued in the future


def test_key_file_is_private_and_not_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "cookie.key"
    generate_key_file(path)
    assert len(read_key_file(path)) == 32 and oct(path.stat().st_mode & 0o777) == "0o600"
    with pytest.raises(FileExistsError):
        generate_key_file(path)
    os.chmod(path, 0o644)
    with pytest.raises(ValueError, match="permissions"):
        read_key_file(path)


def configuration(**changes: Any) -> AgentConfiguration:
    base: dict[str, Any] = {
        "name": "客服",
        "base_capabilities": ["current_time", "knowledge_search"],
    }
    return AgentConfiguration.model_validate({**base, **changes})


def test_eligibility_allows_only_public_knowledge_instructions_and_faq() -> None:
    knowledge = uuid4()
    reference = ResourceReference(resource_id=knowledge, version="1")
    public = frozenset({knowledge})
    ok = configuration(extra_knowledge=[reference.model_dump(mode="json")])
    assert ineligible_reason(ok, public) is None
    assert ineligible_reason(configuration(), frozenset()) is None
    assert "公开" in (ineligible_reason(ok, frozenset()) or "")
    assert "业务能力" in (
        ineligible_reason(configuration(publication_ids=[str(uuid4())]), public) or ""
    )
    assert "问数" in (ineligible_reason(configuration(data_qa_models=[str(uuid4())]), public) or "")
    for capabilities in (["browser"], ["attachments"], ["process_analytics"], None):
        assert ineligible_reason(configuration(base_capabilities=capabilities), public)


class FakeService:
    def __init__(self) -> None:
        self.owned: set[tuple[UUID, UUID]] = set()
        self.available = True
        self.calls: list[str] = []

    def _check(self, link: UUID) -> None:
        if not self.available:
            raise LinkUnavailable(True)

    def describe(self, link: UUID) -> dict[str, str]:
        self._check(link)
        return {"name": "客服", "description": "d"}

    def register(self, link: UUID, visitor: UUID, address: str) -> None:
        self._check(link)
        self.calls.append(f"register:{address}")

    def open_conversation(self, link: UUID, visitor: UUID, address: str, title: str) -> Any:
        self._check(link)
        raise NotYourConversation() if title == "boom" else RuntimeError("not used")

    def conversation(self, link: UUID, visitor: UUID, conversation: UUID) -> Any:
        self._check(link)
        if (visitor, conversation) not in self.owned:
            raise NotYourConversation()
        raise RuntimeError("authorized")


class Reply:
    def __init__(self, status: int, headers: list[tuple[bytes, bytes]], body: bytes) -> None:
        self.status_code, self.body = status, body
        self.headers = {k.decode().lower(): v.decode() for k, v in headers}

    def json(self) -> Any:
        return json.loads(self.body)


class Http:
    """A minimal ASGI client with a cookie jar (the test client package is not installed)."""

    def __init__(self, app: FastAPI) -> None:
        self.app, self.cookies = app, {}  # type: ignore[var-annotated]

    def request(
        self, method: str, path: str, json_body: Any = None, headers: dict[str, str] | None = None
    ) -> Reply:
        body = b"" if json_body is None else json.dumps(json_body).encode()
        raw = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
        raw.append((b"content-type", b"application/json"))
        if self.cookies:
            jar = "; ".join(f"{k}={v}" for k, v in self.cookies.items())
            raw.append((b"cookie", jar.encode()))
        scope = {
            "type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": method,
            "scheme": "https", "path": path, "raw_path": path.encode(), "query_string": b"",
            "headers": raw, "client": ("198.51.100.7", 4000), "server": ("testserver", 443),
        }  # fmt: skip
        sent: list[dict[str, Any]] = []
        incoming = [{"type": "http.request", "body": body, "more_body": False}]

        async def receive() -> dict[str, Any]:
            return incoming.pop(0) if incoming else {"type": "http.disconnect"}

        async def send(message: dict[str, Any]) -> None:
            sent.append(message)

        asyncio.run(self.app(scope, receive, send))  # type: ignore[arg-type]
        start = next(m for m in sent if m["type"] == "http.response.start")
        data = b"".join(m.get("body", b"") for m in sent if m["type"] == "http.response.body")
        reply = Reply(start["status"], start["headers"], data)
        for key, value in start["headers"]:
            if key.lower() == b"set-cookie":
                pair = value.decode().split(";", 1)[0]
                name, _, content = pair.partition("=")
                self.cookies[name] = content
        return reply

    def get(self, path: str, headers: dict[str, str] | None = None) -> Reply:
        return self.request("GET", path, None, headers)

    def post(self, path: str, json: Any = None, headers: dict[str, str] | None = None) -> Reply:
        return self.request("POST", path, json, headers)


@pytest.fixture
def client() -> tuple[Http, FakeService, VisitorCookies]:
    app = FastAPI()
    service = FakeService()
    cookies = VisitorCookies(KEY)
    app.state.visitor_runtime = visitor_api.VisitorRuntime(service, cookies)  # type: ignore[arg-type]
    app.include_router(visitor_api.router)
    return Http(app), service, cookies


def test_first_visit_sets_a_secure_http_only_cookie_without_any_bearer(client: Any) -> None:
    http, service, cookies = client
    reply = http.get(f"/v1/visit/{uuid4()}", headers={"x-forwarded-for": "203.0.113.9, 10.0.0.1"})
    assert reply.status_code == 200 and reply.json()["name"] == "客服"
    header = reply.headers["set-cookie"].lower()
    assert COOKIE_NAME in header and "httponly" in header and "secure" in header
    assert "samesite=lax" in header and f"max-age={MAX_AGE_SECONDS}" in header
    assert service.calls == ["register:203.0.113.9"]
    assert cookies.read(http.cookies.get(COOKIE_NAME)) is not None


def test_posts_need_the_csrf_header_and_a_genuine_cookie(client: Any) -> None:
    http, _, cookies = client
    link = uuid4()
    assert http.post(f"/v1/visit/{link}/conversations", json={}).status_code == 403
    guarded = {"X-ABP-Visitor": "1"}
    assert http.post(f"/v1/visit/{link}/conversations", json={}, headers=guarded).status_code == 404
    http.cookies[COOKIE_NAME] = "forged.value.here"
    assert http.post(f"/v1/visit/{link}/conversations", json={}, headers=guarded).status_code == 404
    http.cookies[COOKIE_NAME] = cookies.issue(uuid4())
    assert (
        http.post(f"/v1/visit/{link}/conversations", json={"x": 1}, headers=guarded).status_code
        == 422
    )


def test_other_visitors_conversations_and_disabled_links_are_refused(client: Any) -> None:
    http, service, cookies = client
    link, mine, theirs = uuid4(), uuid4(), uuid4()
    me, other = uuid4(), uuid4()
    service.owned = {(me, mine), (other, theirs)}
    http.cookies[COOKIE_NAME] = cookies.issue(me)
    assert http.get(f"/v1/visit/{link}/conversations/{theirs}").status_code == 404
    assert http.get(f"/v1/visit/{link}/conversations/{uuid4()}").status_code == 404
    with pytest.raises(RuntimeError, match="authorized"):  # reached the service: ownership held
        http.get(f"/v1/visit/{link}/conversations/{mine}")
    service.available = False
    assert http.get(f"/v1/visit/{link}").json() == {"detail": "当前不可用"}
    assert http.get(f"/v1/visit/{link}/conversations/{mine}").status_code == 403


def test_the_cookie_is_secure_unless_the_installation_is_plain_http(client: Any) -> None:
    http, _, cookies = client
    runtime = http.app.state.visitor_runtime
    assert runtime.secure is True
    runtime.secure = False
    reply = http.get(f"/v1/visit/{uuid4()}")
    header = reply.headers["set-cookie"].lower()
    assert "httponly" in header and "secure" not in header.replace("samesite", "")
