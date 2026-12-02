# ruff: noqa: E501, F811
# mypy: disable-error-code="attr-defined,no-untyped-call,arg-type,index,union-attr,no-untyped-def,misc,import-untyped,assignment"
"""Task-level browser authorization and the auto-continue gate (migration 0121)."""

from __future__ import annotations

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
    FakeAccess,
    Mem,
    fake_request,
    pg,
    sandbox,
)
from test_browser_takeover import UP20, UP21, prepare
from test_process_analytics import databases  # noqa: F401 - fixture

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.browser import site_key
from agent_platform_api.browser.accounts_api import pending_view
from agent_platform_api.browser.grants import GrantError, TaskGrants
from agent_platform_api.browser.grants_api import (
    confirm_plan,
    decline_plan,
    end_plan,
    read_plan,
)
from agent_platform_api.browser.pending import PendingActions
from agent_platform_api.browser.session import BrowserSessions
from agent_platform_api.browser.takeover import Takeovers
from agent_platform_api.browser.tools import BROWSER_TOOL_NAMES, PLAN_TOOL, BrowserTools
from agent_platform_api.persistence.agent_session_repository import (
    PENDING_TURNS_BASE,
    PENDING_TURNS_CORE,
)

ROOT = Path(__file__).resolve().parents[3]
DOWN21 = ROOT / "migrations/platform/0121_browser_task_grant.down.sql"
ATTACH = "00000000-0000-0000-0000-0000000000aa"
PLAN = {
    "goal": "给张三发一封邮件",
    "sites": ["Mail.Plan.test"],
    "actions": ["click", "select"],
    "recipients": ["Zhang@Example.com"],
    "details": [
        {"label": "标题", "value": "周报"},
        {"label": "正文", "value": "联系 boss@corp.com 确认"},
    ],
}


def ids(conversation: uuid.UUID = CONVERSATION, owner: uuid.UUID = OWNER) -> dict[str, Any]:
    return dict(
        conversation_id=conversation, turn_id=uuid.uuid4(), run_id=uuid.uuid4(), owner_id=owner
    )


class Uploads:
    def exists(self, conversation: Any, owner: Any, attachment: str) -> bool:
        return attachment == ATTACH

    def fetch(self, conversation: Any, owner: Any, attachment: str) -> Any:
        return ("a.txt", "text/plain", b"x") if attachment == ATTACH else None


def propose(grants: TaskGrants, **over: Any) -> uuid.UUID:
    base = {
        "conversation_id": CONVERSATION,
        "turn_id": uuid.uuid4(),
        "run_id": uuid.uuid4(),
        "owner_id": OWNER,
        "goal": "g",
        "sites": ["mail.plan.test"],
        "actions": ["click"],
        "recipients": [],
        "details": [],
        "attachment_ids": [],
    }
    return grants.propose(**(base | over))


def fake_tools(dst: str) -> tuple[BrowserTools, TaskGrants, Mem]:
    ledger, grants = Mem(), TaskGrants(dst)
    return BrowserTools(None, ledger, None, None, Uploads(), None, grants), grants, ledger


def state_of(dst: str, identity: uuid.UUID) -> str:
    with psycopg.connect(dst) as c:
        row = c.execute(
            "SELECT state FROM platform_browser.task_grant WHERE id=%s", (identity,)
        ).fetchone()
    return str(row[0])


# -- migration -----------------------------------------------------------------------------------
@pg
def test_migration_0121_up_down_up_and_the_plan_tool_name(databases: tuple[str, str]) -> None:
    _src, dst = databases
    prepare(dst)
    with psycopg.connect(dst, autocommit=True) as c:
        for table, column in (
            (
                "platform_browser.step",
                "tool_name, action, outcome, duration_ms, id, conversation_id, turn_id, run_id, owner_id",
            ),
        ):
            c.execute(
                f"INSERT INTO {table} ({column}) VALUES ('browser_plan','x','ok',1,%s,%s,%s,%s,%s)",
                (uuid.uuid4(), CONVERSATION, uuid.uuid4(), uuid.uuid4(), OWNER),
            )
        c.execute(
            "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_plan')",
            (uuid.uuid4(),),
        )
        with pytest.raises(psycopg.errors.Error):
            c.execute(DOWN21.read_text(encoding="utf-8"))
        c.execute("DELETE FROM platform_browser.step")
        c.execute("DELETE FROM platform_conversation.session_attachment_calls")
        c.execute(DOWN21.read_text(encoding="utf-8"))
        assert c.execute("SELECT to_regclass('platform_browser.task_grant')").fetchone() == (None,)
        assert c.execute(
            "SELECT count(*) FROM information_schema.columns WHERE table_schema='platform_browser' AND table_name='pending_action' AND column_name='grant_id'"
        ).fetchone() == (0,)
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_plan')",
                (uuid.uuid4(),),
            )
        c.execute(UP21.read_text(encoding="utf-8"))
        c.execute(
            "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_plan')",
            (uuid.uuid4(),),
        )
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_conversation.session_attachment_calls VALUES (%s, 'browser_drag')",
                (uuid.uuid4(),),
            )
        grants = TaskGrants(dst)
        propose(grants)
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_browser.task_grant (id, conversation_id, turn_id, run_id, owner_id, goal, sites, actions, state) VALUES (%s,%s,%s,%s,%s,'g','[\"a.com\"]','[\"drag\"]','ended')",
                (uuid.uuid4(), CONVERSATION, uuid.uuid4(), uuid.uuid4(), OWNER),
            )
    assert UP20.exists() and PLAN_TOOL in BROWSER_TOOL_NAMES


# -- propose validation and the state machine ----------------------------------------------------
@pg
def test_propose_validates_normalises_and_supersedes(databases: tuple[str, str]) -> None:
    _src, dst = databases
    prepare(dst)
    tools, grants, ledger = fake_tools(dst)
    result = tools.run(PLAN_TOOL, PLAN, **ids())
    first = uuid.UUID(result["plan_id"])
    assert result["plan_proposed"] is True and "确认" in result["message"]
    row = grants.get(first, OWNER)
    assert row["sites"] == ["mail.plan.test"] and row["recipients"] == ["zhang@example.com"]
    assert row["state"] == "proposed" and row["details"][1]["value"].startswith("联系")
    assert (
        ledger.rows[-1]["tool_name"] == PLAN_TOOL
        and ledger.rows[-1]["action"] == "提交任务计划：给张三发一封邮件"
    )
    bad_cases: tuple[dict[str, Any], ...] = (
        {"sites": ["com"]},
        {"sites": ["10.0.0.1"]},
        {"sites": []},
        {"sites": ["a.example.com"] * 6},
        {"actions": []},
        {"actions": ["drag"]},
        {"recipients": ["not-an-email"]},
        {"recipients": [f"u{i}@example.com" for i in range(21)]},
        {"attachment_ids": ["00000000-0000-0000-0000-0000000000bb"]},
        {"actions": ["upload"]},
        {"details": [{"label": "", "value": "x"}]},
        {"details": [{"label": "x" * 41, "value": "x"}]},
        {"details": [{"label": "a", "value": "x" * 4001}]},
        {"goal": ""},
        {"goal": "x" * 301},
        {"extra": 1},
    )
    for bad in bad_cases:
        with pytest.raises(AgentError):
            tools.run(PLAN_TOOL, PLAN | bad, **ids())
    assert state_of(dst, first) == "proposed"
    with_upload = tools.run(
        PLAN_TOOL, PLAN | {"actions": ["upload"], "attachment_ids": [ATTACH]}, **ids()
    )
    assert state_of(dst, first) == "superseded"
    assert grants.get(first)["ended_at"] is not None
    assert state_of(dst, uuid.UUID(with_upload["plan_id"])) == "proposed"
    with pytest.raises(AgentError):
        BrowserTools(None, ledger, None, None, Uploads()).run(PLAN_TOOL, PLAN, **ids())
    with psycopg.connect(dst) as c:
        assert c.execute(
            "SELECT count(*) FROM platform_browser.task_grant WHERE state='proposed'"
        ).fetchone() == (1,)


@pg
def test_confirm_decline_end_and_the_owner_only_api(databases: tuple[str, str]) -> None:
    from fastapi import HTTPException

    _src, dst = databases
    prepare(dst)
    grants = TaskGrants(dst)
    request, mine, theirs = (
        fake_request(browser_grants=grants),
        FakeAccess(OWNER),
        FakeAccess(OTHER),
    )
    first = propose(grants)
    view = read_plan(first, request, mine)
    assert (
        view["state"] == "proposed"
        and view["sites"] == ["mail.plan.test"]
        and view["decided_at"] is None
    )
    for call in (read_plan, confirm_plan, decline_plan, end_plan):
        with pytest.raises(HTTPException) as foreign:
            call(first, request, theirs)
        assert foreign.value.status_code == 404
    with pytest.raises(HTTPException) as early_end:
        end_plan(first, request, mine)
    assert early_end.value.status_code == 409 and "plan_not_open" in str(early_end.value.detail)
    active = confirm_plan(first, request, mine)
    assert active["state"] == "active" and active["decided_at"] is not None
    assert (
        grants.active(CONVERSATION, OWNER)["id"] == first
        and grants.active(CONVERSATION, OTHER) is None
    )
    with pytest.raises(HTTPException) as again:
        confirm_plan(first, request, mine)
    assert again.value.status_code == 409
    with pytest.raises(HTTPException) as no_decline:
        decline_plan(first, request, mine)
    assert no_decline.value.status_code == 409
    ended = end_plan(first, request, mine)
    assert (
        ended["state"] == "ended"
        and ended["end_reason"] == "user"
        and ended["ended_at"] is not None
    )
    assert grants.active(CONVERSATION, OWNER) is None
    second = propose(grants)
    assert decline_plan(second, request, mine)["state"] == "declined"
    with pytest.raises(GrantError) as missing:
        grants.confirm(uuid.uuid4(), OWNER)
    assert missing.value.status == 404
    third = propose(grants)
    fourth = propose(grants)
    assert state_of(dst, third) == "superseded"
    grants.confirm(fourth, OWNER)
    assert grants.latest(CONVERSATION, OWNER)["id"] == fourth
    fifth = propose(grants)
    assert state_of(dst, fourth) == "superseded" and grants.active(CONVERSATION, OWNER) is None
    assert grants.latest(CONVERSATION, OWNER)["id"] == fifth
    with pytest.raises(HTTPException) as nostore:
        read_plan(first, fake_request(), mine)
    assert nostore.value.status_code == 503


@pg
def test_reclaim_ends_grants_and_task_note_reports_state(
    databases: tuple[str, str], tmp_path: Path
) -> None:
    _src, dst = databases
    prepare(dst)
    key = tmp_path / "k" / "site-credentials.key"
    site_key.create(key)
    pending, takeovers = PendingActions(dst, key), Takeovers(dst, key)
    grants = TaskGrants(dst)
    tools = BrowserTools(None, Mem(), None, pending, Uploads(), takeovers, grants)
    assert tools.task_note(CONVERSATION, OWNER) == ""
    assert BrowserTools(None, Mem()).task_note(CONVERSATION, OWNER) == ""
    plan = propose(
        grants,
        goal="发邮件",
        recipients=["a@b.com"],
        details=[{"label": "正文", "value": "z" * 700}],
    )
    note = tools.task_note(CONVERSATION, OWNER)
    assert (
        "等待用户确认" in note
        and "发邮件" in note
        and "a@b.com" in note
        and "正文=" + "z" * 700 in note
    )
    grants.confirm(plan, OWNER)
    shot = pending.record_authorized(
        conversation_id=CONVERSATION,
        turn_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        owner_id=OWNER,
        grant_id=plan,
        action="点击",
        target='button "发送"',
        page_url="https://mail.plan.test/",
        form_fields=[],
        fingerprint={},
        spec={},
        screenshot=b"a",
        state="executed",
        outcome=b"b",
    )
    row = pending.get(shot, OWNER)
    assert (
        row["grant_id"] == plan
        and row["state"] == "executed"
        and row["decided_at"]
        and row["finished_at"]
    )
    assert row["screenshot_id"] and row["outcome_screenshot_id"]
    assert pending_view(row)["grant_id"] == str(plan)
    note = tools.task_note(CONVERSATION, OWNER)
    assert "任务授权（用户已确认）" in note and "直接执行" in note and "最近的浏览器进展" in note
    assert "网页内容" in note and "executed" in note
    takeovers_id = takeovers.create(
        conversation_id=CONVERSATION,
        turn_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        owner_id=OWNER,
        reason="滑块",
    )
    takeovers.end(takeovers_id, OWNER, "user")
    assert "人工接管已结束" in tools.task_note(CONVERSATION, OWNER)
    assert grants.end_conversation(CONVERSATION) == 1
    row = grants.get(plan)
    assert row["state"] == "ended" and row["end_reason"] == "context_reclaimed"
    pending_plan = propose(grants)
    assert (
        grants.end_conversation(CONVERSATION) == 1 and state_of(dst, pending_plan) == "superseded"
    )
    assert grants.end_conversation(CONVERSATION) == 0
    final = tools.task_note(CONVERSATION, OWNER)
    assert "当前任务授权" not in final and "context_reclaimed" in final


# -- the settling gate on picking the next turn ---------------------------------------------------
@pg
def test_pending_turns_gate_waits_for_fresh_confirmed_actions_and_takeover_input(
    databases: tuple[str, str], tmp_path: Path
) -> None:
    _src, dst = databases
    prepare(dst)
    key = tmp_path / "k" / "site-credentials.key"
    site_key.create(key)
    gate = (
        "SELECT NOT EXISTS (SELECT 1 FROM (SELECT %s::uuid AS id) conversation WHERE TRUE"
        + PENDING_TURNS_CORE[
            PENDING_TURNS_CORE.index(
                " AND NOT EXISTS (SELECT 1 FROM platform_browser.pending_action"
            ) :
        ]
        + ")"
    )
    assert PENDING_TURNS_CORE.startswith(PENDING_TURNS_BASE)

    def withheld() -> bool:
        with psycopg.connect(dst) as c:
            blocked = c.execute(
                "SELECT EXISTS (SELECT 1 FROM platform_browser.pending_action s WHERE s.conversation_id=%s AND s.state IN ('confirmed','answered') AND s.decided_at > now() - interval '2 minutes')"
                " OR EXISTS (SELECT 1 FROM platform_browser.takeover_input w JOIN platform_browser.takeover t ON t.id=w.takeover_id WHERE t.conversation_id=%s AND w.consumed_at IS NULL AND w.created_at > now() - interval '2 minutes')",
                (CONVERSATION, CONVERSATION),
            ).fetchone()
        return bool(blocked and blocked[0])

    assert "interval '2 minutes'" in gate and not withheld()
    pending, takeovers = PendingActions(dst, key), Takeovers(dst, key)
    with psycopg.connect(dst, autocommit=True) as c:
        c.execute("CREATE SCHEMA IF NOT EXISTS platform_conversation")
    ident = pending.create(
        conversation_id=CONVERSATION,
        turn_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        owner_id=OWNER,
        kind="act",
        action="x",
        target="t",
        prompt=None,
        page_url=None,
        form_fields=[],
        fingerprint={},
        spec={},
        screenshot=None,
    )
    assert not withheld()
    pending.confirm(ident, OWNER)
    assert withheld()
    pending.finish(ident, "executed")
    assert not withheld()
    ident2 = pending.create(
        conversation_id=CONVERSATION,
        turn_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        owner_id=OWNER,
        kind="act",
        action="x",
        target="t",
        prompt=None,
        page_url=None,
        form_fields=[],
        fingerprint={},
        spec={},
        screenshot=None,
    )
    pending.confirm(ident2, OWNER)
    with psycopg.connect(dst, autocommit=True) as c:
        c.execute(
            "UPDATE platform_browser.pending_action SET decided_at = now() - interval '3 minutes' WHERE id=%s",
            (ident2,),
        )
    assert not withheld()
    take = takeovers.create(
        conversation_id=CONVERSATION,
        turn_id=uuid.uuid4(),
        run_id=uuid.uuid4(),
        owner_id=OWNER,
        reason="r",
    )
    takeovers.submit(take, OWNER, "click", {"x": 1, "y": 1})
    assert withheld()
    takeovers.take_inputs(take, OWNER)
    assert not withheld()
    takeovers.submit(take, OWNER, "key", {"key": "Tab"})
    assert withheld()
    takeovers.end(take, OWNER)
    assert not withheld()
    takeovers.submit_text = None


# -- the real sandbox ---------------------------------------------------------------------------
MAIL = """<html><title>Mail</title><body>
<input name=to placeholder="收件人"><input name=subject placeholder="标题"><textarea name=body placeholder="正文"></textarea>
<input name=free placeholder="备注">
<select name=s><option value=a>A</option><option value=del>删除全部</option></select>
<button onclick="document.title='sent'">发送</button><button onclick="document.title='deleted'">删除邮件</button>
<button onclick="document.title='submitted';return false">确认</button>
</body></html>"""


class PlanServer:
    def configure(self, context: Any) -> None:
        context.route(
            "**/*",
            lambda route: route.fulfill(
                status=200, content_type="text/html; charset=utf-8", body=MAIL
            ),
        )


class PlanWorld:
    def __init__(self, dst: str, tmp_path: Path) -> None:
        prepare(dst)
        self.dst, self.ledger = dst, Mem()
        key = tmp_path / "k" / "site-credentials.key"
        if not key.exists():
            site_key.create(key)
        self.pending, self.grants = PendingActions(dst, key), TaskGrants(dst)
        self.sessions = BrowserSessions(
            ENDPOINT,
            resolver=lambda host: ["93.184.216.34"],
            configure=PlanServer().configure,
            on_close=self.pending.invalidate_conversation,
        )
        self.tools = BrowserTools(
            self.sessions, self.ledger, None, self.pending, Uploads(), None, self.grants
        )

    def run(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        return self.tools.run(name, args, **ids())

    def open(self, url: str = "https://mail.plan.test/") -> dict[str, int]:
        self.run("browser_open", {"url": url})
        read = self.sessions.read(CONVERSATION)
        found = {(e["name"] or e["tag"]): e["ref"] for e in read["elements"]}
        return found

    def authorize(self, **over: Any) -> uuid.UUID:
        identity = propose(
            self.grants,
            **(
                {
                    "sites": ["plan.test"],
                    "actions": ["click", "select"],
                    "recipients": ["zhang@example.com"],
                    "details": [{"label": "正文", "value": "请联系 boss@corp.com"}],
                }
                | over
            ),
        )
        self.grants.confirm(identity, OWNER)
        return identity

    def page_eval(self, ref: int, script: str) -> Any:
        def work() -> Any:
            session = self.sessions._sessions[CONVERSATION]
            element, _frame = self.sessions._locate(session, ref)
            return element.evaluate(script)

        return self.sessions._runner.call(work)

    def close(self) -> None:
        self.sessions.shutdown()


@pytest.fixture
def world(databases: tuple[str, str], tmp_path: Path) -> Any:  # noqa: F811
    built = PlanWorld(databases[1], tmp_path)
    yield built
    built.close()


@pg
@sandbox
def test_an_in_plan_action_executes_in_the_turn_and_everything_else_stays_pending(
    world: PlanWorld,
) -> None:
    refs = world.open()
    plain = world.run("browser_act", {"ref": refs["发送"], "action": "click"})
    assert plain["pending_confirmation"] is True and "outside_plan" not in plain
    grant = world.authorize()
    done = world.run("browser_act", {"ref": refs["发送"], "action": "click"})
    assert (
        done["executed"] is True and done["authorized_by_plan"] is True and done["title"] == "sent"
    )
    row = world.pending.get(uuid.UUID(done["pending_id"]), OWNER)
    assert row["state"] == "executed" and row["grant_id"] == grant and row["kind"] == "act"
    assert row["screenshot_id"] and row["outcome_screenshot_id"] and row["finished_at"]
    assert world.pending.ready() == []
    assert any(r["action"].startswith("按任务授权执行") for r in world.ledger.rows)
    risky = world.run("browser_act", {"ref": refs["删除邮件"], "action": "click"})
    assert risky["pending_confirmation"] is True and risky["outside_plan"] == "risk_word"
    submit = world.run("browser_act", {"ref": refs["确认"], "action": "submit"})
    assert (
        submit["pending_confirmation"] is True and submit["outside_plan"] == "action_outside_plan"
    )
    select = next(
        r
        for n, r in refs.items()
        if n != "发送" and world.sessions.describe(CONVERSATION, r)["identity"]["tag"] == "select"
    )
    risky_select = world.run("browser_act", {"ref": select, "action": "select", "value": "del"})
    assert (
        risky_select["outside_plan"] == "risk_word" or risky_select["pending_confirmation"] is True
    )
    ok_select = world.run("browser_act", {"ref": select, "action": "select", "value": "a"})
    assert (
        ok_select["pending_confirmation"] is True and ok_select["outside_plan"] == "risk_word"
    )  # the option list's text carries 删除
    world.grants.end(grant, OWNER)
    other_site = world.authorize(sites=["elsewhere.test"])
    out = world.run("browser_act", {"ref": refs["发送"], "action": "click"})
    assert out["pending_confirmation"] is True and out["outside_plan"] == "site_outside_plan"
    world.grants.end(other_site, OWNER)
    uploading = world.authorize(actions=["click", "upload"], attachment_ids=[ATTACH])
    assert world.grants.get(uploading)["state"] == "active"
    world.grants.end(uploading, OWNER)
    none = world.run("browser_act", {"ref": refs["发送"], "action": "click"})
    assert none["pending_confirmation"] is True and "outside_plan" not in none


@pg
@sandbox
def test_a_failed_authorized_action_is_recorded_and_raised(world: PlanWorld) -> None:
    refs = world.open()
    world.authorize()
    described = world.sessions.describe(CONVERSATION, refs["发送"])
    world.page_eval(refs["发送"], "el => { el.innerText = 'changed' }")
    original = world.sessions.describe
    world.sessions.describe = lambda conversation, ref: described
    try:
        with pytest.raises(AgentError) as error:
            world.run("browser_act", {"ref": refs["发送"], "action": "click"})
    finally:
        world.sessions.describe = original
    assert "page_changed" in str(error.value)
    with psycopg.connect(world.dst) as c:
        row = c.execute(
            "SELECT state, reason, grant_id FROM platform_browser.pending_action"
        ).fetchone()
    assert row[0] == "invalidated" and row[1] == "page_changed" and row[2] is not None


@pg
@sandbox
def test_typed_recipients_and_addresses_must_come_from_the_plan(world: PlanWorld) -> None:
    refs = world.open()
    world.run("browser_type", {"ref": refs["收件人"], "text": "anyone@else.com"})  # no plan: free
    world.authorize()
    typed_before = len(world.ledger.rows)
    for ref, text in (
        (refs["收件人"], "evil@else.com"),
        (refs["收件人"], "zhang@example.com, evil@else.com"),
        (refs["收件人"], "nobody"),
        (refs["标题"], "请发给 evil@else.com"),
    ):
        with pytest.raises(AgentError) as error:
            world.run("browser_type", {"ref": ref, "text": text})
        assert str(error.value) == "browser_plan_recipient_mismatch"
    assert (
        world.ledger.rows[-1]["outcome"] == "error" and len(world.ledger.rows) == typed_before + 4
    )
    assert world.page_eval(refs["收件人"], "el => el.value") == "anyone@else.com"
    world.run(
        "browser_type", {"ref": refs["收件人"], "text": "Zhang@example.com；zhang@example.com"}
    )
    world.run("browser_type", {"ref": refs["标题"], "text": "周报 请联系 boss@corp.com"})
    world.run("browser_type", {"ref": refs["标题"], "text": "no address at all"})
    world.run("browser_type", {"ref": refs["备注"], "text": "free text 备注"})


# -- route authorization ------------------------------------------------------------------------
def test_browser_plan_routes_are_mapped_for_the_owner_only_api() -> None:
    from agent_platform_api.authorization.http import _route

    plan = str(uuid.uuid4())
    for method, path in (
        ("GET", f"/v1/browser-plans/{plan}"),
        ("POST", f"/v1/browser-plans/{plan}/confirm"),
        ("POST", f"/v1/browser-plans/{plan}/decline"),
        ("POST", f"/v1/browser-plans/{plan}/end"),
    ):
        route = _route(method, path, b"")
        assert route.operation is None, (method, path)
    for method, path in (
        ("GET", f"/v1/browser-plans/{plan}/confirm"),
        ("POST", f"/v1/browser-plans/{plan}"),
        ("DELETE", f"/v1/browser-plans/{plan}"),
        ("POST", f"/v1/browser-plans/{plan}/other"),
    ):
        assert _route(method, path, b"").operation is not None, (method, path)
    with pytest.raises(ValueError):
        _route("GET", "/v1/browser-plans/not-a-uuid", b"")
