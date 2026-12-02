# ruff: noqa: E501, F811
# mypy: disable-error-code="attr-defined,no-untyped-call,arg-type,index,union-attr,no-untyped-def,misc,import-untyped,assignment"
"""Human takeover of the agent browser (Stage D3)."""

from __future__ import annotations

import logging
import time
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest
from test_browser_d2 import (
    CONVERSATION,
    ENDPOINT,
    OTHER,
    OWNER,
    UP17,
    UP18,
    FakeAccess,
    Mem,
    fake_request,
    pg,
    sandbox,
)
from test_process_analytics import databases  # noqa: F401 - fixture

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.browser import site_key
from agent_platform_api.browser.session import BrowserSessions
from agent_platform_api.browser.takeover import (
    KEYS,
    MAX_QUEUE,
    TakeoverError,
    Takeovers,
    validate_input,
)
from agent_platform_api.browser.takeover_api import (
    InputBody,
    end_takeover,
    read_frame,
    read_takeover,
    send_input,
)
from agent_platform_api.browser.takeover_worker import TakeoverWorker
from agent_platform_api.browser.tools import BrowserTools

ROOT = Path(__file__).resolve().parents[3]
UP19 = ROOT / "migrations/platform/0119_browser_session_calls.up.sql"
UP20, DOWN20 = (
    ROOT / "migrations/platform/0120_browser_takeover.up.sql",
    ROOT / "migrations/platform/0120_browser_takeover.down.sql",
)
UP21 = ROOT / "migrations/platform/0121_browser_task_grant.up.sql"
SECRET = "sms-code-4821"


@pytest.fixture(autouse=True)
def _remove_scratch_tables(request: pytest.FixtureRequest) -> Any:
    """Scratch tables must not outlive the test: the real session suites own these names."""
    dst = request.getfixturevalue("databases")[1] if "databases" in request.fixturenames else None
    yield
    if dst is not None:
        with psycopg.connect(dst, autocommit=True) as c:
            c.execute("DROP SCHEMA IF EXISTS platform_browser CASCADE")
            c.execute("DROP TABLE IF EXISTS platform_conversation.session_attachment_calls")
            if c.execute(
                "SELECT count(*) FROM information_schema.columns WHERE table_schema='platform_conversation' AND table_name='heads'"
            ).fetchone() == (1,):
                c.execute("DROP TABLE platform_conversation.heads")


# -- input validation --------------------------------------------------------------------------
def test_inputs_are_validated_against_the_viewport_and_the_allowlist() -> None:
    assert validate_input("click", {"x": 10, "y": 20}) == {"x": 10.0, "y": 20.0}
    for bad in (
        {"x": -1, "y": 0},
        {"x": 1281, "y": 0},
        {"x": 0, "y": 801},
        {"x": "1", "y": 1},
        {"x": True, "y": 1},
        {"x": 1},
        {"x": 1, "y": 1, "z": 2},
        {"x": float("nan"), "y": 1},
    ):
        with pytest.raises(TakeoverError):
            validate_input("click", bad)
    for key in KEYS:
        assert validate_input("key", {"key": key}) == {"key": key}
    for key in ("F5", "Control", "a", "Delete", "Meta", "Alt", "Shift", "Space", ""):
        with pytest.raises(TakeoverError):
            validate_input("key", {"key": key})
    assert validate_input("wheel", {"x": 5, "y": 5, "dx": 0, "dy": -300})["dy"] == -300.0
    for bad in (
        {"x": 5, "y": 5, "dx": 0, "dy": 5000},
        {"x": 5, "y": 5, "dx": 0},
        {"x": 5000, "y": 5, "dx": 0, "dy": 1},
    ):
        with pytest.raises(TakeoverError):
            validate_input("wheel", bad)
    path = {
        "points": [
            {"x": 1, "y": 2, "t": 0},
            {"x": 50, "y": 2, "t": 120},
            {"x": 90, "y": 3, "t": 250},
        ]
    }
    assert len(validate_input("drag", path)["points"]) == 3
    for bad in (
        {"points": [{"x": 1, "y": 2, "t": 0}]},
        {"points": [{"x": 1, "y": 2, "t": 5}, {"x": 2, "y": 2, "t": 1}]},
        {"points": [{"x": 1, "y": 2, "t": 0}, {"x": 2000, "y": 2, "t": 1}]},
        {"points": [{"x": 1, "y": 2, "t": 0}, {"x": 2, "y": 2, "t": 99999}]},
        {"points": [{"x": 1, "y": 2, "t": 0}] * 301},
        {"points": [{"x": 1, "y": 2}] * 2},
        {"path": []},
    ):
        with pytest.raises(TakeoverError):
            validate_input("drag", bad)
    assert validate_input("text", None, "abc") is None
    for args in ((None, ""), (None, "x" * 501), ({"x": 1}, "abc"), (None, None)):
        with pytest.raises(TakeoverError):
            validate_input("text", args[0], args[1])
    with pytest.raises(TakeoverError):
        validate_input("click", {"x": 1, "y": 1}, "text")
    with pytest.raises(TakeoverError):
        validate_input("hover", {"x": 1, "y": 1})


# -- database ------------------------------------------------------------------------------------
def prepare(dsn: str) -> None:
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute("DROP SCHEMA IF EXISTS platform_browser CASCADE")
        c.execute("CREATE SCHEMA IF NOT EXISTS platform_conversation")
        c.execute("CREATE TABLE IF NOT EXISTS platform_conversation.heads (id uuid PRIMARY KEY)")
        c.execute(
            "INSERT INTO platform_conversation.heads VALUES (%s) ON CONFLICT DO NOTHING",
            (CONVERSATION,),
        )
        c.execute("DROP TABLE IF EXISTS platform_conversation.session_attachment_calls")
        c.execute(
            "CREATE TABLE platform_conversation.session_attachment_calls (id uuid PRIMARY KEY, tool_name text NOT NULL, CONSTRAINT session_attachment_calls_tool_name_check CHECK (tool_name IN ('list_attachments','read_attachment','current_time','search_knowledge','query_process_metrics','show_chart')))"
        )
        c.execute(UP19.read_text(encoding="utf-8"))
        c.execute(UP17.read_text(encoding="utf-8"))
        c.execute(UP18.read_text(encoding="utf-8"))
        c.execute(UP20.read_text(encoding="utf-8"))
        c.execute(UP21.read_text(encoding="utf-8"))


@pg
def test_migration_0120_up_down_up_and_the_handoff_tool_name(databases: tuple[str, str]) -> None:
    _src, dst = databases
    prepare(dst)
    run = uuid.uuid4()
    with psycopg.connect(dst, autocommit=True) as c:
        c.execute(
            "INSERT INTO platform_browser.step (id, conversation_id, turn_id, run_id, owner_id, tool_name, action, outcome, duration_ms) VALUES (%s,%s,%s,%s,%s,'browser_handoff','x','ok',1)",
            (uuid.uuid4(), CONVERSATION, uuid.uuid4(), run, OWNER),
        )
        c.execute(
            "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_handoff')",
            (uuid.uuid4(),),
        )
        with pytest.raises(psycopg.errors.Error):
            c.execute(DOWN20.read_text(encoding="utf-8"))
        c.execute("DELETE FROM platform_browser.step")
        c.execute("DELETE FROM platform_conversation.session_attachment_calls")
        c.execute(DOWN20.read_text(encoding="utf-8"))
        assert c.execute(
            "SELECT to_regclass('platform_browser.takeover'), to_regclass('platform_browser.takeover_input')"
        ).fetchone() == (None, None)
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_handoff')",
                (uuid.uuid4(),),
            )
        c.execute(UP20.read_text(encoding="utf-8"))
        c.execute(
            "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_handoff')",
            (uuid.uuid4(),),
        )
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_drag')",
                (uuid.uuid4(),),
            )


def store(dst: str, tmp_path: Path) -> Takeovers:
    key = tmp_path / "k" / "site-credentials.key"
    if not key.exists():
        site_key.create(key)
    return Takeovers(dst, key)


def new_takeover(takeovers: Takeovers, conversation: uuid.UUID = CONVERSATION) -> uuid.UUID:
    return takeovers.create(
        conversation_id=conversation,
        turn_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        owner_id=OWNER,
        reason="滑块验证",
    )


@pg
def test_takeover_lifecycle_owner_only_ordered_input_and_text_erasure(
    databases: tuple[str, str], tmp_path: Path
) -> None:
    _src, dst = databases
    prepare(dst)
    takeovers = store(dst, tmp_path)
    identity = new_takeover(takeovers)
    assert new_takeover(takeovers) == identity  # one open takeover per conversation
    assert (
        takeovers.get(identity, OTHER) is None and takeovers.get(identity, OWNER)["state"] == "open"
    )
    with pytest.raises(TakeoverError) as stranger:
        takeovers.submit(identity, OTHER, "click", {"x": 1, "y": 1})
    assert stranger.value.status == 404
    assert takeovers.frame(identity, OWNER) is None
    takeovers.put_frame(identity, b"\xff\xd8jpeg", "image/jpeg")
    takeovers.put_frame(identity, b"\xff\xd8jpeg2", "image/jpeg")
    frame = takeovers.frame(identity, OWNER)
    assert (
        frame["seq"] == 2
        and frame["image"] == b"\xff\xd8jpeg2"
        and (frame["width"], frame["height"]) == (1280, 800)
    )
    assert takeovers.frame(identity, OTHER) is None
    first = takeovers.submit(identity, OWNER, "click", {"x": 10, "y": 10})
    takeovers.submit(identity, OWNER, "text", text=SECRET)
    takeovers.submit(identity, OWNER, "key", {"key": "Enter"})
    last = takeovers.submit(
        identity, OWNER, "drag", {"points": [{"x": 1, "y": 1, "t": 0}, {"x": 9, "y": 9, "t": 40}]}
    )
    assert last > first
    with psycopg.connect(dst) as c:
        raw = c.execute(
            "SELECT text_ciphertext, text_length FROM platform_browser.takeover_input WHERE kind='text'"
        ).fetchone()
        assert SECRET.encode() not in bytes(raw[0]) and raw[1] == len(SECRET)
        assert SECRET not in repr(
            c.execute("SELECT * FROM platform_browser.takeover_input").fetchall()
        )
    taken = takeovers.take_inputs(identity, OWNER)
    assert [k for k, _v in taken] == ["click", "text", "key", "drag"] and taken[1][
        1
    ] == SECRET  # order kept, text readable once
    with psycopg.connect(dst) as c:
        assert c.execute(
            "SELECT text_ciphertext, text_nonce FROM platform_browser.takeover_input WHERE kind='text'"
        ).fetchone() == (None, None)  # erased
        assert c.execute(
            "SELECT count(*) FROM platform_browser.takeover_input WHERE consumed_at IS NULL"
        ).fetchone() == (0,)
    assert takeovers.take_inputs(identity, OWNER) == []
    counts = takeovers.get(identity)["input_counts"]
    assert counts == {"click": 1, "text": len(SECRET), "key": 1, "drag": 1} and SECRET not in repr(
        counts
    )
    assert takeovers.end(identity, OTHER) is False and takeovers.get(identity)["state"] == "open"
    assert takeovers.end(identity, OWNER) is True and takeovers.end(identity, OWNER) is False
    with pytest.raises(TakeoverError) as ended:
        takeovers.submit(identity, OWNER, "click", {"x": 1, "y": 1})
    assert ended.value.code == "takeover_ended"
    assert [r["id"] for r in takeovers.unreported()] == [identity]
    takeovers.mark_reported(identity)
    assert takeovers.unreported() == []
    again = new_takeover(takeovers)
    assert again != identity  # a new takeover may follow an ended one


@pg
def test_queue_limit_reclaim_ends_open_takeovers_and_unreadable_text_is_dropped(
    databases: tuple[str, str], tmp_path: Path
) -> None:
    _src, dst = databases
    prepare(dst)
    takeovers = store(dst, tmp_path)
    identity = new_takeover(takeovers)
    for _ in range(MAX_QUEUE):
        takeovers.submit(identity, OWNER, "key", {"key": "Tab"})
    with pytest.raises(TakeoverError) as full:
        takeovers.submit(identity, OWNER, "key", {"key": "Tab"})
    assert full.value.status == 429
    takeovers.submit_text = None
    assert takeovers.end_conversation(CONVERSATION) == 1
    row = takeovers.get(identity)
    assert row["state"] == "ended" and row["end_reason"] == "context_reclaimed"
    with psycopg.connect(dst) as c:
        assert c.execute(
            "SELECT count(*) FROM platform_browser.takeover_input WHERE consumed_at IS NULL"
        ).fetchone() == (0,)  # nothing left to replay
    assert takeovers.end_conversation(CONVERSATION) == 0
    keyless = Takeovers(dst, None)
    other = new_takeover(takeovers, CONVERSATION)
    with pytest.raises(TakeoverError) as nokey:
        keyless.submit(other, OWNER, "text", text="abc")
    assert nokey.value.status == 503
    takeovers.submit(other, OWNER, "text", text=SECRET)
    wrong = Takeovers(dst, tmp_path / "other" / "site-credentials.key")
    site_key.create(tmp_path / "other" / "site-credentials.key")
    assert (
        wrong.take_inputs(other, OWNER) == []
    )  # a different key cannot read it, and the row is consumed


@pg
def test_the_takeover_api_is_owner_only_and_validates(
    databases: tuple[str, str], tmp_path: Path
) -> None:
    from fastapi import HTTPException

    _src, dst = databases
    prepare(dst)
    takeovers = store(dst, tmp_path)
    request, mine, theirs = (
        fake_request(browser_takeovers=takeovers),
        FakeAccess(OWNER),
        FakeAccess(OTHER),
    )
    identity = new_takeover(takeovers)
    view = read_takeover(identity, request, mine)
    assert (
        view["state"] == "open"
        and view["viewport"] == {"width": 1280, "height": 800}
        and view["reason"] == "滑块验证"
    )
    with pytest.raises(HTTPException) as foreign:
        read_takeover(identity, request, theirs)
    assert foreign.value.status_code == 404
    with pytest.raises(HTTPException) as noframe:
        read_frame(identity, request, mine)
    assert noframe.value.status_code == 404
    takeovers.put_frame(identity, b"\xff\xd8abc")
    frame = read_frame(identity, request, mine)
    assert frame["media_type"] == "image/jpeg" and frame["seq"] == 1 and frame["image_base64"]
    with pytest.raises(HTTPException):
        read_frame(identity, request, theirs)
    assert (
        send_input(identity, InputBody(kind="click", payload={"x": 3, "y": 4}), request, mine)[
            "sequence"
        ]
        > 0
    )
    with pytest.raises(HTTPException) as bad:
        send_input(identity, InputBody(kind="click", payload={"x": 99999, "y": 4}), request, mine)
    assert bad.value.status_code == 422
    with pytest.raises(HTTPException) as foreign_input:
        send_input(identity, InputBody(kind="click", payload={"x": 3, "y": 4}), request, theirs)
    assert foreign_input.value.status_code == 404
    with pytest.raises(HTTPException) as denied_end:
        end_takeover(identity, request, theirs)
    assert denied_end.value.status_code == 404 and takeovers.get(identity)["state"] == "open"
    assert end_takeover(identity, request, mine)["state"] == "ended"
    with pytest.raises(HTTPException) as late:
        send_input(identity, InputBody(kind="key", payload={"key": "Enter"}), request, mine)
    assert late.value.status_code == 409
    with pytest.raises(HTTPException) as nostore:
        read_takeover(identity, fake_request(), mine)
    assert nostore.value.status_code == 503
    with pytest.raises(ValueError):
        InputBody.model_validate({"kind": "hover"})


# -- tool ---------------------------------------------------------------------------------------
class FakeSessions:
    def __init__(self, has: bool = True) -> None:
        self.has = has

    def has_session(self, conversation: Any) -> bool:
        return self.has


class FakeTakeovers:
    def __init__(self) -> None:
        self.created: list[dict[str, Any]] = []

    def create(self, **kw: Any) -> uuid.UUID:
        self.created.append(kw)
        return uuid.UUID(int=len(self.created))


def test_browser_handoff_creates_a_takeover_and_tells_the_model_to_stop() -> None:
    ledger, takeovers = Mem(), FakeTakeovers()
    tools = BrowserTools(FakeSessions(), ledger, takeovers=takeovers)
    ids = dict(
        conversation_id=uuid.uuid4(), turn_id=uuid.uuid4(), run_id=uuid.uuid4(), owner_id=OWNER
    )
    result = tools.run("browser_handoff", {"reason": "出现滑块验证，需要你拖动"}, **ids)
    assert (
        result["handoff_requested"] is True
        and result["takeover_id"] == str(uuid.UUID(int=1))
        and "停止" in result["message"]
    )
    assert takeovers.created[0]["reason"] == "出现滑块验证，需要你拖动" and ledger.rows[0][
        "action"
    ].startswith("请求用户接管：")
    for bad in ({}, {"reason": ""}, {"reason": "x", "extra": 1}, {"reason": 5}):
        with pytest.raises(AgentError):
            tools.run("browser_handoff", bad, **ids)
    with pytest.raises(AgentError) as nopage:
        BrowserTools(FakeSessions(False), ledger, takeovers=takeovers).run(
            "browser_handoff", {"reason": "x"}, **ids
        )
    assert "no_page_open" in str(nopage.value)
    with pytest.raises(AgentError):
        BrowserTools(FakeSessions(), ledger).run("browser_handoff", {"reason": "x"}, **ids)


# -- the real sandbox ---------------------------------------------------------------------------
PAGE = """<html><title>Captcha</title><body style="margin:0">
<div id=track style="position:absolute;left:100px;top:300px;width:500px;height:40px;background:#ccc"><div id=knob style="position:absolute;left:0;top:0;width:40px;height:40px;background:#06c"></div></div>
<button id=target style="position:absolute;left:100px;top:100px;width:120px;height:50px" onclick="window.clicked=(window.clicked||0)+1;document.title='clicked '+window.clicked">Target</button>
<input id=field style="position:absolute;left:100px;top:200px;width:300px;height:30px">
<a id=local href="http://127.0.0.1:9/private" style="position:absolute;left:700px;top:100px;width:200px;height:40px;display:block">Private link</a>
<script>
window.events=[];let drag=null;const knob=document.getElementById('knob');
const log=(kind,e)=>window.events.push({kind,x:e.clientX,y:e.clientY,t:performance.now()});
knob.addEventListener('mousedown',e=>{drag={startX:e.clientX,left:0};log('down',e)});
window.addEventListener('mousemove',e=>{if(drag){log('move',e);knob.style.left=Math.min(460,Math.max(0,e.clientX-drag.startX))+'px'}});
window.addEventListener('mouseup',e=>{if(drag){log('up',e);drag=null}});
</script></body></html>"""


class Server:
    def configure(self, context: Any) -> None:
        context.route(
            "**/*", lambda route: route.fulfill(status=200, content_type="text/html", body=PAGE)
        )


class TakeoverWorld:
    def __init__(self, dst: str, tmp_path: Path) -> None:
        prepare(dst)
        self.ledger = Mem()
        self.takeovers = store(dst, tmp_path)
        self.sessions = BrowserSessions(
            ENDPOINT,
            resolver=lambda host: ["93.184.216.34"],
            configure=Server().configure,
            on_close=self.takeovers.end_conversation,
        )
        self.tools = BrowserTools(self.sessions, self.ledger, takeovers=self.takeovers)
        self.worker = TakeoverWorker(self.sessions, self.takeovers, self.ledger)
        self.clock = 1000.0
        self.sessions.open(CONVERSATION, "https://pages.example.test/captcha")
        result = self.tools.run(
            "browser_handoff",
            {"reason": "滑块验证"},
            conversation_id=CONVERSATION,
            turn_id=uuid.uuid4(),
            run_id=uuid.uuid4(),
            owner_id=OWNER,
        )
        self.id = uuid.UUID(result["takeover_id"])

    def tick(self) -> int:
        self.clock += 2
        return self.worker.run_once(self.clock)

    def page(self, script: str) -> Any:
        return self.sessions._runner.call(
            lambda: self.sessions._sessions[CONVERSATION].page.evaluate(script)
        )

    def close(self) -> None:
        self.sessions.shutdown()


@pytest.fixture
def takeover_world(databases: tuple[str, str], tmp_path: Path) -> Any:
    world = TakeoverWorld(databases[1], tmp_path)
    yield world
    world.close()


@pg
@sandbox
def test_live_frame_refreshes_and_clicks_text_and_keys_land(takeover_world: TakeoverWorld) -> None:
    world = takeover_world
    world.tick()
    first = world.takeovers.frame(world.id, OWNER)
    assert first["image"][:3] == b"\xff\xd8\xff" and first["seq"] == 1  # a JPEG of the live page
    world.takeovers.submit(world.id, OWNER, "click", {"x": 160, "y": 125})
    world.takeovers.submit(world.id, OWNER, "click", {"x": 250, "y": 215})
    world.takeovers.submit(world.id, OWNER, "text", text="hello 163")
    world.takeovers.submit(world.id, OWNER, "key", {"key": "Backspace"})
    assert world.tick() == 4
    assert (
        world.page("window.clicked") == 1
        and world.page("document.getElementById('field').value") == "hello 16"
    )
    assert (
        world.takeovers.frame(world.id, OWNER)["seq"] > first["seq"]
    )  # the frame shows the effect


@pg
@sandbox
def test_a_recorded_drag_is_replayed_with_its_own_path_and_timing(
    takeover_world: TakeoverWorld,
) -> None:
    world = takeover_world
    path = [
        {"x": 120 + i * 20, "y": 320, "t": i * 40} for i in range(0, 15)
    ]  # 14 moves over 560 ms, 120 -> 400
    world.takeovers.submit(world.id, OWNER, "drag", {"points": path})
    started = time.monotonic()
    assert world.tick() == 1
    elapsed = time.monotonic() - started
    events = world.page("window.events")
    kinds = [e["kind"] for e in events]
    assert kinds[0] == "down" and kinds[-1] == "up" and kinds.count("move") == len(path) - 1
    assert [round(e["x"]) for e in events if e["kind"] == "move"] == [
        p["x"] for p in path[1:]
    ]  # the user's own path
    span = events[-2]["t"] - events[0]["t"]
    assert 400 <= span <= 900 and elapsed >= 0.5  # replayed at the user's speed, not instantly
    assert float(
        world.page("parseFloat(document.getElementById('knob').style.left)")
    ) == pytest.approx(400 - 120, abs=1)


@pg
@sandbox
def test_the_guard_still_blocks_navigation_during_a_takeover_and_user_input_is_not_logged(
    takeover_world: TakeoverWorld, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    world = takeover_world
    world.takeovers.submit(
        world.id, OWNER, "click", {"x": 750, "y": 120}
    )  # the link to a private address
    world.tick()
    world.takeovers.submit(world.id, OWNER, "text", text=SECRET)
    world.tick()
    session = world.sessions._sessions[CONVERSATION]
    deadline = time.time() + 5
    while "address_blocked" not in session.blocked and time.time() < deadline:
        world.sessions.read(CONVERSATION)
    assert "address_blocked" in session.blocked  # the user's click did not get past the guard
    assert "127.0.0.1" not in world.page("location.href")
    assert SECRET not in caplog.text and SECRET not in repr(world.ledger.rows)


@pg
@sandbox
def test_ending_reports_one_ledger_step_and_a_reclaimed_context_ends_the_takeover(
    databases: tuple[str, str], tmp_path: Path
) -> None:
    world = TakeoverWorld(databases[1], tmp_path)
    try:
        world.takeovers.submit(world.id, OWNER, "click", {"x": 160, "y": 125})
        world.takeovers.submit(world.id, OWNER, "text", text=SECRET)
        world.tick()
        world.takeovers.end(world.id, OWNER)
        world.tick()
        steps = [r for r in world.ledger.rows if r["tool_name"] == "browser_handoff"]
        ended = [r for r in steps if r["action"].startswith("人工接管结束")]
        assert (
            len(ended) == 1
            and "点击 1" in ended[0]["action"]
            and f"输入 {len(SECRET)} 个字符" in ended[0]["action"]
        )
        assert ended[0]["screenshot"][:3] == b"\xff\xd8\xff" and SECRET not in repr(
            world.ledger.rows
        )
        world.tick()
        assert (
            len([r for r in world.ledger.rows if r["action"].startswith("人工接管结束")]) == 1
        )  # reported once
        again = uuid.UUID(
            world.tools.run(
                "browser_handoff",
                {"reason": "再来一次"},
                conversation_id=CONVERSATION,
                turn_id=uuid.uuid4(),
                run_id=uuid.uuid4(),
                owner_id=OWNER,
            )["takeover_id"]
        )
        world.sessions.end(CONVERSATION)  # the context is reclaimed
        row = world.takeovers.get(again)
        assert row["state"] == "ended" and row["end_reason"] == "context_reclaimed"
        with pytest.raises(TakeoverError):
            world.takeovers.submit(again, OWNER, "key", {"key": "Enter"})
    finally:
        world.close()
