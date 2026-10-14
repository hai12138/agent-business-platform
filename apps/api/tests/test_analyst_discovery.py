"""Scoped Analyst discovery through real ASGI/auth checks and memory-only ports."""

import asyncio
import json
import socket
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID, uuid4

import psycopg
import pytest
from dsh_integration_support import FIXTURE_TOKEN, IntegrationCase, MemoryDirectory
from fastapi import FastAPI
from starlette.types import Message

from agent_platform_api.analyst.api import router
from agent_platform_api.analyst.domain import AnalystError
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.http import AccessMiddleware
from agent_platform_api.persistence import analyst_repository
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository


@pytest.fixture(autouse=True)
def no_io(monkeypatch: pytest.MonkeyPatch) -> None:
    def forbidden(*_args: object, **_kwargs: object) -> Any:
        raise AssertionError("discovery tests cannot access a database or network")

    monkeypatch.setattr(psycopg, "connect", forbidden)
    monkeypatch.setattr(socket, "getaddrinfo", forbidden)
    monkeypatch.setattr(socket, "create_connection", forbidden)
    monkeypatch.setattr(socket.socket, "connect", forbidden)


def app_for(case: IntegrationCase, *, configured: bool = True) -> FastAPI:
    app = FastAPI()
    app.state.access_application = case.access
    if configured:
        app.state.analyst_application = case.analyst
    app.include_router(router)
    app.add_middleware(AccessMiddleware, access=case.access)
    return app


def request(app: FastAPI, url: str, token: str | None = FIXTURE_TOKEN) -> tuple[int, Any]:
    async def run() -> tuple[int, Any]:
        sent: list[Message] = []
        path = urlsplit(url)

        async def receive() -> Message:
            return {"type": "http.request", "body": b"", "more_body": False}

        async def send(message: Message) -> None:
            sent.append(message)

        await app(
            {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "GET",
                "scheme": "https",
                "path": path.path,
                "raw_path": path.path.encode(),
                "query_string": path.query.encode(),
                "root_path": "",
                "headers": [(b"authorization", f"Bearer {token}".encode())] if token else [],
                "server": ("offline.example.test", 443),
                "client": ("127.0.0.1", 1),
            },
            receive,
            send,
        )
        status = next(item["status"] for item in sent if item["type"] == "http.response.start")
        body = b"".join(
            item.get("body", b"") for item in sent if item["type"] == "http.response.body"
        )
        return status, json.loads(body)

    return asyncio.run(run())


def test_http_scoped_discovery_restores_retained_conversation_without_writing() -> None:
    case = IntegrationCase()
    conversation, turn = case.start_turn()
    before = dict(case.state.data["conversations"]), dict(case.state.data["turns"])
    status, data = request(
        app_for(case), f"/v1/analyst-conversations?business_id={conversation.business_id}"
    )
    assert status == 200 and data == [conversation.model_dump(mode="json")]
    assert before == (case.state.data["conversations"], case.state.data["turns"])
    assert case.state.data["turns"][turn.id].status == "accepted"
    assert not case.state.data["admissions"] and not case.state.data["claims"]


def test_http_discovery_orders_and_bounds_results_for_only_this_business_and_owner() -> None:
    case = IntegrationCase()
    original, _ = case.start_turn()
    values = []
    for index in range(61):
        row = original.model_copy(
            update={
                "id": UUID(int=index + 1),
                "created_at": original.created_at + timedelta(seconds=index // 2),
            }
        )
        case.state.data["conversations"][row.id] = row
        values.append(row)
    foreign = original.model_copy(update={"id": uuid4(), "owner_id": uuid4()})
    other_business = original.model_copy(update={"id": uuid4(), "business_id": uuid4()})
    case.state.data["conversations"][foreign.id] = foreign
    case.state.data["conversations"][other_business.id] = other_business
    expected = sorted(
        [original, *values], key=lambda item: (item.created_at, item.id), reverse=True
    )[:50]
    status, data = request(
        app_for(case), f"/v1/analyst-conversations?business_id={original.business_id}"
    )
    assert status == 200 and [item["id"] for item in data] == [str(item.id) for item in expected]


@pytest.mark.parametrize(
    "query",
    [
        "",
        "?business_id=bad",
        "?owner_id=00000000-0000-0000-0000-000000000001",
        "?business_id={id}&owner_id={id}",
        "?business_id={id}&business_id={id}",
    ],
)
def test_discovery_rejects_missing_invalid_or_widening_scope(query: str) -> None:
    case = IntegrationCase()
    conversation, _ = case.start_turn()
    status, _ = request(
        app_for(case), "/v1/analyst-conversations" + query.format(id=conversation.business_id)
    )
    assert status == 422


def test_discovery_requires_current_human_business_read_and_owner() -> None:
    case = IntegrationCase()
    conversation, _ = case.start_turn()
    url = f"/v1/analyst-conversations?business_id={conversation.business_id}"
    app = app_for(case)
    assert request(app, url, token=None)[0] == 401
    role = case.security.policies[0].role_id
    case.access.directory = MemoryDirectory(case.state, Subject(uuid4(), SubjectKind.HUMAN), role)
    assert request(app, url)[0] == 403
    case.access.directory = MemoryDirectory(case.state, Subject(uuid4(), SubjectKind.SERVICE), role)
    assert request(app, url)[0] == 403
    case.access.directory = MemoryDirectory(case.state, case.actor, role)
    case.security.revoke_all()
    assert request(app, url)[0] == 403


def test_missing_application_and_other_routes_remain_closed() -> None:
    case = IntegrationCase()
    conversation, _ = case.start_turn()
    url = f"/v1/analyst-conversations?business_id={conversation.business_id}"
    assert request(app_for(case, configured=False), url)[0] == 503
    assert request(app_for(case), "/v1/analyst-conversations/all")[0] in (403, 422)
    assert request(app_for(case), "/v1/analyst-conversations/unknown/export")[0] == 403


@pytest.mark.parametrize("field", ["business_id", "owner_id"])
def test_discovery_rejects_repository_records_outside_exact_scope(
    monkeypatch: pytest.MonkeyPatch, field: str
) -> None:
    case = IntegrationCase()
    conversation, _ = case.start_turn()
    forged = conversation.model_copy(update={field: uuid4()})
    monkeypatch.setattr(case.analyst.repository, "for_business", lambda *_args: (forged,))
    url = f"/v1/analyst-conversations?business_id={conversation.business_id}"
    assert request(app_for(case), url)[0] == 403


def test_discovery_empty_owned_business_returns_no_conversations() -> None:
    case = IntegrationCase()
    conversation, _ = case.start_turn()
    case.state.data["conversations"].clear()
    url = f"/v1/analyst-conversations?business_id={conversation.business_id}"
    assert request(app_for(case), url) == (200, [])


def test_postgres_discovery_uses_bounded_parameterized_scope_and_integrity_checks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    case = IntegrationCase()
    conversation, _ = case.start_turn()
    payload = conversation.model_dump(mode="json")
    calls: list[tuple[str, tuple[UUID, UUID]]] = []

    class FakeConnection:
        def execute(self, sql: str, params: tuple[UUID, UUID]) -> "FakeConnection":
            calls.append((sql, params))
            return self

        def fetchall(self) -> list[tuple[dict[str, Any]]]:
            return [(payload,)]

    @contextmanager
    def connect(_dsn: str) -> Iterator[FakeConnection]:
        yield FakeConnection()

    monkeypatch.setattr(analyst_repository, "platform_connection", connect)
    repository = PostgresAnalystRepository("unused offline fixture")
    assert repository.for_business(conversation.business_id, conversation.owner_id) == (
        conversation,
    )
    sql, params = calls[0]
    assert params == (conversation.business_id, conversation.owner_id)
    assert "WHERE business_id=%s AND owner_id=%s" in sql
    assert "ORDER BY (payload->>'created_at')::timestamptz DESC,id DESC LIMIT 50" in sql
    assert str(conversation.business_id) not in sql and str(conversation.owner_id) not in sql
    payload["request_hash"] = "0" * 64
    with pytest.raises(AnalystError, match="analyst_integrity_conflict"):
        repository.for_business(conversation.business_id, conversation.owner_id)
