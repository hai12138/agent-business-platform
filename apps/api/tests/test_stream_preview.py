import json
from uuid import uuid4

import pytest

from agent_platform_api.agent.turn_stream import (
    MAX_STREAMS_PER_SUBJECT,
    TooManyStreams,
    TurnStreamHub,
)
from agent_platform_api.provider_execution.dsh_session import DshSessionStepTransport
from agent_platform_api.provider_execution.stream_preview import (
    MAX_PAYLOAD_BYTES,
    SseDeltaParser,
    StepStream,
    event_payload,
)


def sse(*deltas: dict) -> bytes:
    return b"".join(
        b"data: " + json.dumps({"choices": [{"delta": d}]}, ensure_ascii=False).encode() + b"\n\n"
        for d in deltas
    )


def test_parser_handles_split_events_and_split_multibyte() -> None:
    raw = sse({"content": "你好"}, {"content": "，世界"}) + b"data: [DONE]\n\n"
    parser, text = SseDeltaParser(), ""
    for i in range(len(raw)):
        piece, _ = parser.feed(raw[i : i + 1])
        text += piece
    assert text == "你好，世界"


def test_parser_reports_reasoning_without_content_and_ignores_tool_calls() -> None:
    parser = SseDeltaParser()
    text, thinking = parser.feed(sse({"reasoning_content": "secret thoughts"}))
    assert (text, thinking) == ("", True)
    text, thinking = parser.feed(
        sse({"tool_calls": [{"function": {"arguments": "{}"}}]}, {"content": None})
    )
    assert (text, thinking) == ("", False)
    assert parser.feed(b"data: {not json}\n\n") == ("", False)


def test_step_stream_coalesces_and_never_forwards_reasoning() -> None:
    sent: list[dict] = []
    now = [0.0]
    stream = StepStream(uuid4(), 0, lambda p: sent.append(json.loads(p)), clock=lambda: now[0])
    stream(sse({"content": "a"}))
    assert sent == []
    now[0] = 0.2
    stream(sse({"content": "b"}, {"reasoning_content": "r"}))
    assert [(e["k"], e["d"]) for e in sent] == [("text", "ab")]
    stream.end()
    assert [e["k"] for e in sent] == ["text", "step_end"]
    assert "r" not in json.dumps(sent[0]["d"])
    assert [e["q"] for e in sent] == [1, 2]


def test_step_stream_failure_disables_the_tap_only() -> None:
    def broken(_: str) -> None:
        raise RuntimeError("boom")

    stream = StepStream(uuid4(), 0, broken, clock=lambda: 10.0)
    stream(sse({"content": "x"}))
    stream.end()
    assert stream.disabled
    stream(sse({"content": "y"}))  # a disabled tap stays silent and never raises
    stream.end()


def test_payload_never_exceeds_the_notify_limit() -> None:
    payload = event_payload(uuid4(), 1, 1, "text", "字" * 5000)
    assert len(payload.encode()) <= MAX_PAYLOAD_BYTES


def test_transport_carries_the_tap_without_changing_its_validation() -> None:
    tap = lambda chunk: None  # noqa: E731
    plain, tapped = DshSessionStepTransport(()), DshSessionStepTransport((), tap)
    assert plain.stream is None and tapped.stream is tap
    assert plain.evidence_kind == tapped.evidence_kind


def test_hub_fans_out_to_two_listeners_and_limits_streams_per_subject() -> None:
    hub, turn, subject = TurnStreamHub("unused"), uuid4(), uuid4()
    hub._thread = object()  # type: ignore[assignment]  # no database in this unit test
    a, b = hub.subscribe(turn, subject), hub.subscribe(turn, uuid4())
    other = hub.subscribe(uuid4(), uuid4())
    hub.dispatch(event_payload(turn, 0, 1, "text", "hi"))
    assert a.get_nowait()["d"] == "hi" and b.get_nowait()["d"] == "hi" and other.empty()
    hub.dispatch("not json")
    for _ in range(MAX_STREAMS_PER_SUBJECT - 1):
        hub.subscribe(uuid4(), subject)
    with pytest.raises(TooManyStreams):
        hub.subscribe(uuid4(), subject)
    hub.unsubscribe(turn, subject, a)
    hub.subscribe(uuid4(), subject)


# --- tickets and the two routes -------------------------------------------------------------

from fastapi import FastAPI  # noqa: E402

from agent_platform_api.agent import turn_api  # noqa: E402
from agent_platform_api.agent.agent_session_read import AgentSessionReader  # noqa: E402
from agent_platform_api.agent.api import get_subject  # noqa: E402
from agent_platform_api.agent.errors import AgentError  # noqa: E402
from agent_platform_api.agent.turn import ConversationTurns  # noqa: E402
from agent_platform_api.authorization.domain import Subject, SubjectKind  # noqa: E402
from agent_platform_api.authorization.errors import AccessDeniedError  # noqa: E402


def test_tickets_are_single_use_expire_and_store_only_a_digest() -> None:
    from agent_platform_api.agent.turn_stream import StreamTickets

    now = [0.0]
    tickets = StreamTickets(clock=lambda: now[0], ttl=60.0)
    subject, conversation, turn = uuid4(), uuid4(), uuid4()
    ticket = tickets.issue(subject, conversation, turn)
    assert ticket not in tickets._grants and len(tickets._grants) == 1  # noqa: SLF001
    grant = tickets.consume(ticket)
    assert grant is not None and (grant.subject, grant.turn) == (subject, turn)
    assert tickets.consume(ticket) is None
    expiring = tickets.issue(subject, conversation, turn)
    now[0] = 61.0
    assert tickets.consume(expiring) is None
    assert tickets.consume("not-a-ticket-" * 3) is None


class _Reader(AgentSessionReader):
    def __init__(self, owner: Subject, turn: object, status: str = "running") -> None:
        self.owner, self.turn, self.status = owner, turn, status

    def view(self, conversation_id, turn_id, *, subject, trace_id):  # type: ignore[no-untyped-def]
        if turn_id != self.turn:
            raise AgentError("turn_not_found")
        if subject.id != self.owner.id:
            raise AccessDeniedError()
        return {"is_session": True, "run_status": self.status, "items": []}


class _Turns(ConversationTurns):
    def __init__(self, status: str) -> None:
        self.status = status
        self.repository = self  # type: ignore[assignment]

    def get(self, turn_id):  # type: ignore[no-untyped-def]
        return type("T", (), {"status": self.status})()


def _app(status: str = "accepted") -> tuple[FastAPI, Subject, object]:
    from agent_platform_api.agent.turn_stream import TurnStreamHub

    owner, turn = Subject(uuid4(), SubjectKind.HUMAN), uuid4()
    app = FastAPI()
    app.include_router(turn_api.router)
    app.include_router(turn_api.stream_router)
    app.state.agent_session_reader = _Reader(owner, turn)
    app.state.turn_stream_hub = TurnStreamHub("unused")
    app.state.turn_stream_hub._thread = object()  # noqa: SLF001
    app.state.conversation_turns = _Turns(status)
    app.state.current = {"subject": owner}
    from fastapi.responses import JSONResponse

    app.add_exception_handler(AccessDeniedError, lambda r, e: JSONResponse({}, status_code=403))
    app.add_exception_handler(AgentError, lambda r, e: JSONResponse({}, status_code=404))
    app.dependency_overrides[get_subject] = lambda: app.state.current["subject"]
    return app, owner, turn


def test_ticket_issue_owner_other_user_and_unknown_turn(monkeypatch: pytest.MonkeyPatch) -> None:
    from test_access_http import access_request

    monkeypatch.setattr(turn_api, "get_access", lambda request: None)
    app, owner, turn = _app()
    base = f"/v1/conversations/{uuid4()}/turns/"
    status, body = access_request(app, "POST", f"{base}{turn}/stream-ticket", {})
    assert status == 200 and isinstance(body, dict) and body["expires_in"] == 60
    assert len(str(body["ticket"])) >= 40
    app.state.current["subject"] = Subject(uuid4(), SubjectKind.HUMAN)
    assert access_request(app, "POST", f"{base}{turn}/stream-ticket", {})[0] == 403
    app.state.current["subject"] = owner
    assert access_request(app, "POST", f"{base}{uuid4()}/stream-ticket", {})[0] in (403, 404)


def test_stream_rejects_bad_reused_or_over_cap_tickets_and_streams_for_a_valid_one(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import asyncio

    from test_access_http import access_request

    monkeypatch.setattr(turn_api, "get_access", lambda request: None)
    app, owner, turn = _app(status="completed")
    hub = app.state.turn_stream_hub
    assert access_request(app, "POST", "/v1/turn-streams", {"ticket": "x" * 30})[0] == 401
    ticket = hub.tickets.issue(owner.id, uuid4(), turn)
    request = type("R", (), {"app": app})()

    async def stream_once() -> list[str]:
        response = await turn_api.turn_stream(turn_api.StreamTicket(ticket=ticket), request)  # type: ignore[arg-type]
        hub.dispatch(event_payload(turn, 0, 1, "text", "你好"))
        hub.dispatch(event_payload(turn, 0, 2, "turn_end", ""))
        return [chunk async for chunk in response.body_iterator]  # type: ignore[misc]

    chunks = asyncio.run(stream_once())
    assert '"d":"你好"' in str(chunks[0]) and '"k":"turn_end"' in str(chunks[-1])
    assert access_request(app, "POST", "/v1/turn-streams", {"ticket": ticket})[0] == 401
    for _ in range(MAX_STREAMS_PER_SUBJECT):
        hub.subscribe(uuid4(), owner.id)
    capped = hub.tickets.issue(owner.id, uuid4(), turn)
    assert access_request(app, "POST", "/v1/turn-streams", {"ticket": capped})[0] == 429


def test_many_open_streams_do_not_block_a_normal_request(monkeypatch: pytest.MonkeyPatch) -> None:
    import asyncio
    import time

    from fastapi.concurrency import run_in_threadpool

    monkeypatch.setattr(turn_api, "get_access", lambda request: None)
    app, owner, turn = _app()
    hub = app.state.turn_stream_hub
    request = type("R", (), {"app": app})()

    async def scenario() -> float:
        opened = []
        for _ in range(60):  # far more than the threadpool size (default 40)
            ticket = hub.tickets.issue(uuid4(), uuid4(), turn)
            response = await turn_api.turn_stream(turn_api.StreamTicket(ticket=ticket), request)  # type: ignore[arg-type]
            iterator = response.body_iterator.__aiter__()  # type: ignore[attr-defined]
            opened.append(asyncio.ensure_future(iterator.__anext__()))
        await asyncio.sleep(0.2)
        started = time.monotonic()
        await run_in_threadpool(lambda: sum(range(1000)))
        elapsed = time.monotonic() - started
        hub.dispatch(event_payload(turn, 0, 1, "turn_end", ""))
        await asyncio.gather(*opened)
        return elapsed

    assert asyncio.run(scenario()) < 1.0


def test_request_scope_remember_and_remembered_are_scoped_and_never_leak() -> None:
    from agent_platform_api.request_scope import remember, remembered, request_read_memo

    remember(("k", 1), "outside")  # a no-op outside a scope
    assert remembered(("k", 1)) == (False, None)
    with request_read_memo():
        assert remembered(("k", 1)) == (False, None)
        remember(("k", 1), "inside")
        assert remembered(("k", 1)) == (True, "inside")
    with request_read_memo():
        assert remembered(("k", 1)) == (False, None)
