# ruff: noqa: E501, F811
# mypy: disable-error-code="attr-defined,no-untyped-call,arg-type,index,union-attr,no-untyped-def"
"""Site accounts, browser_login, confirmed browser_act and secure input (Stage D2)."""

from __future__ import annotations

import logging
import os
import socket
import stat
import uuid
from pathlib import Path
from typing import Any

import psycopg
import pytest
from test_analytics_postgres import ADMIN
from test_process_analytics import databases  # noqa: F401, F811 - fixture

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.browser import site_key
from agent_platform_api.browser.accounts_api import (
    AccountBody,
    AccountPatch,
    AnswerBody,
    answer_pending,
    cancel_pending,
    confirm_pending,
    create_account,
    delete_account,
    list_accounts,
    pending_view,
    read_pending,
    update_account,
)
from agent_platform_api.browser.actions_worker import BrowserActionWorker
from agent_platform_api.browser.pending import PendingActions, PendingError
from agent_platform_api.browser.session import BrowserSessions
from agent_platform_api.browser.site_accounts import SiteAccountError, SiteAccountStore
from agent_platform_api.browser.site_match import host_matches_site, normalise_host, normalise_site
from agent_platform_api.browser.tools import D2_TOOL_NAMES, BrowserTools

pg = pytest.mark.skipif(ADMIN is None, reason="test DB required")
ROOT = Path(__file__).resolve().parents[3]
UP17, UP18 = (
    ROOT / "migrations/platform/0117_browser_steps.up.sql",
    ROOT / "migrations/platform/0118_browser_site_accounts_actions.up.sql",
)
DOWN18 = ROOT / "migrations/platform/0118_browser_site_accounts_actions.down.sql"
CONVERSATION, OWNER, OTHER = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
PASSWORD, USERNAME, CODE = "Tr0ub4dor&3-pw", "alice@example.com", "493817"
ENDPOINT = "ws://127.0.0.1:19460/"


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


def _sandbox_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 19460), timeout=1):
            return True
    except OSError:
        return False


sandbox = pytest.mark.skipif(not _sandbox_up(), reason="browser sandbox container not running")


# -- site matching ----------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("host", "site", "expected"),
    [
        ("example.com", "example.com", True),
        ("mail.example.com", "example.com", True),
        ("a.b.example.com", "example.com", True),
        ("EXAMPLE.com.", "example.com", True),
        ("example.com", "mail.example.com", False),
        ("example.com.evil.net", "example.com", False),
        ("badexample.com", "example.com", False),
        ("evilexample.com", "example.com", False),
        ("example.com@evil.net", "example.com", False),
        ("xn--bcher-kva.example", "bücher.example", True),
        ("shop.bücher.example", "xn--bcher-kva.example", True),
        ("xn--bcher-kva.example.evil.net", "bücher.example", False),
        ("mail.example.com:8443", "example.com", True),
        ("127.0.0.1", "127.0.0.1", False),
        ("a.co.uk", "co.uk", False),
        ("example.co.uk", "example.co.uk", True),
        ("evil.co.uk", "example.co.uk", False),
        ("", "example.com", False),
        ("example.com", "", False),
        ("example.com", "com", False),
        ("[::1]", "example.com", False),
    ],
)
def test_the_page_host_must_belong_to_the_account_site(
    host: str, site: str, expected: bool
) -> None:
    assert host_matches_site(host, site) is expected


def test_sites_are_normalised_and_unsafe_ones_refused() -> None:
    assert normalise_site("Mail.Example.COM") == "mail.example.com"
    assert normalise_site("bücher.example") == "xn--bcher-kva.example"
    for bad in (
        "com",
        "co.uk",
        "github.io",
        "10.0.0.1",
        "example.com/path",
        "a b.com",
        "user@example.com",
        "",
        "-bad.com",
        "1.2.3.4",
        "123.456",
    ):
        assert normalise_site(bad) is None, bad
    assert normalise_host("example.com:99") == "example.com"


# -- the key file -----------------------------------------------------------------------------
def test_the_key_file_is_private_created_once_and_never_overwritten(tmp_path: Path) -> None:
    path = tmp_path / "browser" / "site-credentials.key"
    created = site_key.create(path)
    assert (
        stat.S_IMODE(path.stat().st_mode) == 0o600
        and stat.S_IMODE(path.parent.stat().st_mode) == 0o700
    )
    assert site_key.read(path).id == created.id and "REDACTED" in repr(created)
    with pytest.raises(FileExistsError):
        site_key.create(path)
    os.chmod(path, 0o644)
    with pytest.raises(site_key.SiteKeyError):
        site_key.read(path)
    os.chmod(path, 0o600)
    os.chmod(path.parent, 0o755)
    with pytest.raises(site_key.SiteKeyError):
        site_key.read(path)
    os.chmod(path.parent, 0o700)
    path.write_text('{"schema_version": "model-master-key/1", "key_id": "x", "key": "y"}')
    with pytest.raises(site_key.SiteKeyError):  # a model credential key is not accepted
        site_key.read(path)
    assert site_key.discover(tmp_path / "nowhere") is None


def test_the_setup_tool_creates_the_key_only_when_missing(tmp_path: Path) -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "browser_setup", ROOT / "tools/local_acceptance/browser_setup.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    path, created = module.ensure_key(tmp_path)
    again, second = module.ensure_key(tmp_path)
    assert (
        created is True
        and second is False
        and path == again
        and stat.S_IMODE(path.stat().st_mode) == 0o600
    )


# -- database fixtures ------------------------------------------------------------------------
def prepare(dsn: str) -> None:
    with psycopg.connect(dsn, autocommit=True) as c:
        c.execute("DROP SCHEMA IF EXISTS platform_browser CASCADE")
        c.execute("CREATE SCHEMA IF NOT EXISTS platform_conversation")
        c.execute("CREATE TABLE IF NOT EXISTS platform_conversation.heads (id uuid PRIMARY KEY)")
        c.execute(
            "INSERT INTO platform_conversation.heads VALUES (%s) ON CONFLICT DO NOTHING",
            (CONVERSATION,),
        )
        c.execute(UP17.read_text(encoding="utf-8"))
        c.execute(UP18.read_text(encoding="utf-8"))
        c.execute("ALTER TABLE platform_browser.pending_action ADD COLUMN grant_id uuid NULL")


@pg
def test_migration_0118_up_down_up_and_the_extended_tool_names(databases: tuple[str, str]) -> None:  # noqa: F811
    _src, dst = databases
    prepare(dst)
    with psycopg.connect(dst, autocommit=True) as c:
        run = uuid.uuid4()
        for tool in (
            "browser_accounts",
            "browser_login",
            "browser_act",
            "browser_ask_user",
            "browser_open",
        ):
            c.execute(
                "INSERT INTO platform_browser.step (id, conversation_id, turn_id, run_id, owner_id, tool_name, action, outcome, duration_ms) VALUES (%s,%s,%s,%s,%s,%s,'x','ok',1)",
                (uuid.uuid4(), CONVERSATION, uuid.uuid4(), run, OWNER, tool),
            )
        with pytest.raises(psycopg.errors.Error):
            c.execute(DOWN18.read_text(encoding="utf-8"))  # D2 steps are retained
        c.execute("DELETE FROM platform_browser.step")
        c.execute(DOWN18.read_text(encoding="utf-8"))
        assert c.execute(
            "SELECT to_regclass('platform_browser.pending_action'), to_regclass('platform_browser.site_credential')"
        ).fetchone() == (None, None)
        with pytest.raises(psycopg.errors.CheckViolation):
            c.execute(
                "INSERT INTO platform_browser.step (id, conversation_id, turn_id, run_id, owner_id, tool_name, action, outcome, duration_ms) VALUES (%s,%s,%s,%s,%s,'browser_act','x','ok',1)",
                (uuid.uuid4(), CONVERSATION, uuid.uuid4(), run, OWNER),
            )
        c.execute(UP18.read_text(encoding="utf-8"))
        assert c.execute("SELECT count(*) FROM platform_browser.site_credential").fetchone() == (0,)


def accounts(dsn: str, tmp_path: Path) -> SiteAccountStore:
    path = tmp_path / "k" / "site-credentials.key"
    if not path.exists():
        site_key.create(path)
    return SiteAccountStore(dsn, path)


@pg
def test_site_accounts_are_encrypted_owner_only_and_write_only(
    databases: tuple[str, str], tmp_path: Path
) -> None:  # noqa: F811
    _src, dst = databases
    prepare(dst)
    store = accounts(dst, tmp_path)
    created = store.create(OWNER, "工作邮箱", "Mail.Example.com", USERNAME, PASSWORD)
    identity = uuid.UUID(created["id"])
    assert created == {"id": created["id"], "label": "工作邮箱", "site": "mail.example.com"}
    listing = store.list(OWNER)
    assert (
        [set(a) for a in listing] == [{"id", "label", "site", "updated_at"}]
        and USERNAME not in repr(listing)
        and PASSWORD not in repr(listing)
    )
    assert store.list(OTHER) == []
    with psycopg.connect(dst) as c:
        row = c.execute(
            "SELECT nonce, ciphertext, label, site FROM platform_browser.site_credential"
        ).fetchone()
        raw = bytes(row[0]) + bytes(row[1]) + str(row[2:]).encode()
    assert USERNAME.encode() not in raw and PASSWORD.encode() not in raw and len(row[0]) == 12
    revealed = store.reveal(OWNER, identity)
    assert (revealed.username, revealed.password) == (USERNAME, PASSWORD) and PASSWORD not in repr(
        revealed
    )
    with pytest.raises(SiteAccountError) as stranger:
        store.reveal(OTHER, identity)
    assert stranger.value.status == 404
    # a copied row does not decrypt for another owner, site or id (associated data)
    with psycopg.connect(dst, autocommit=True) as c:
        c.execute("UPDATE platform_browser.site_credential SET owner_id = %s", (OTHER,))
    with pytest.raises(SiteAccountError) as moved:
        store.reveal(OTHER, identity)
    assert moved.value.code == "site_account_unreadable"
    with psycopg.connect(dst, autocommit=True) as c:
        c.execute("UPDATE platform_browser.site_credential SET owner_id = %s", (OWNER,))
    # a partial update keeps the other secret; the password is only ever replaced
    store.update(OWNER, identity, "个人邮箱", None, None, "new-" + PASSWORD)
    assert (
        store.reveal(OWNER, identity).username,
        store.reveal(OWNER, identity).password,
        store.reveal(OWNER, identity).label,
    ) == (USERNAME, "new-" + PASSWORD, "个人邮箱")
    store.update(OWNER, identity, None, "example.org", "bob", None)
    after = store.reveal(OWNER, identity)
    assert (after.site, after.username, after.password) == ("example.org", "bob", "new-" + PASSWORD)
    with pytest.raises(SiteAccountError):
        store.update(OTHER, identity, "x", None, None, None)
    for bad in (("", "example.com"), ("ok", "com"), ("ok", "10.0.0.1")):
        with pytest.raises(SiteAccountError):
            store.create(OWNER, bad[0], bad[1], "u", "p")
    with pytest.raises(SiteAccountError):
        store.create(OWNER, "ok", "example.com", "", "p")
    store.delete(OWNER, identity)
    assert store.list(OWNER) == []
    with psycopg.connect(dst) as c:
        assert c.execute(
            "SELECT deleted_at IS NOT NULL, octet_length(ciphertext) FROM platform_browser.site_credential"
        ).fetchone() == (True, 0)  # the ciphertext is wiped
    with pytest.raises(SiteAccountError):
        store.delete(OWNER, identity)
    with pytest.raises(SiteAccountError) as missing_key:
        SiteAccountStore(dst, tmp_path / "absent" / "x.key").create(
            OWNER, "k", "example.com", "u", "p"
        )
    assert missing_key.value.status == 503


class FakeAccess:
    def __init__(self, subject: uuid.UUID) -> None:
        self._subject = subject

    def current_subject(self) -> Any:
        return type("S", (), {"id": self._subject})()


def fake_request(**state: Any) -> Any:
    return type("R", (), {"app": type("A", (), {"state": type("St", (), state)()})()})()


@pg
def test_the_account_api_never_returns_secrets_and_is_owner_only(
    databases: tuple[str, str], tmp_path: Path
) -> None:  # noqa: F811
    from fastapi import HTTPException

    _src, dst = databases
    prepare(dst)
    request = fake_request(site_accounts=accounts(dst, tmp_path))
    mine, theirs = FakeAccess(OWNER), FakeAccess(OTHER)
    created = create_account(
        AccountBody(label="邮箱", site="example.com", username=USERNAME, password=PASSWORD),
        request,
        mine,
    )
    assert set(created) == {"id", "label", "site"}
    assert list_accounts(request, theirs) == [] and len(list_accounts(request, mine)) == 1
    identity = uuid.UUID(created["id"])
    updated = update_account(identity, AccountPatch(password="x" * 8), request, mine)
    assert set(updated) == {"id", "label", "site"}
    with pytest.raises(HTTPException) as foreign:
        update_account(identity, AccountPatch(label="steal"), request, theirs)
    assert foreign.value.status_code == 404
    with pytest.raises(HTTPException):
        delete_account(identity, request, theirs)
    for payload in (list_accounts(request, mine), created, updated):
        assert USERNAME not in repr(payload) and PASSWORD not in repr(payload)
    delete_account(identity, request, mine)
    with pytest.raises(HTTPException) as no_store:
        list_accounts(fake_request(), mine)
    assert no_store.value.status_code == 503
    with pytest.raises(ValueError):
        AccountPatch.model_validate({"username": "u", "extra": 1})


# -- pending actions --------------------------------------------------------------------------
def make_pending(store: PendingActions, kind: str = "act", **over: Any) -> uuid.UUID:
    return store.create(
        **(
            {
                "conversation_id": CONVERSATION,
                "turn_id": uuid.uuid4(),
                "run_id": uuid.uuid4(),
                "owner_id": OWNER,
                "kind": kind,
                "action": "提交表单",
                "target": 'button "Go"',
                "prompt": "验证码" if kind == "ask_user" else None,
                "page_url": "https://pages.example.test/",
                "form_fields": [
                    {"name": "q", "type": "text", "value": "hi"},
                    {"name": "pw", "type": "password", "state": "filled"},
                ],
                "fingerprint": {"identity": {"tag": "button"}},
                "spec": {"ref": 1, "action": "submit"},
                "screenshot": b"\x89PNG-fake",
            }
            | over
        )
    )


@pg
def test_pending_decisions_are_owner_only_single_use_and_input_is_encrypted_then_erased(
    databases: tuple[str, str], tmp_path: Path
) -> None:  # noqa: F811
    _src, dst = databases
    prepare(dst)
    store = PendingActions(dst, tmp_path / "k" / "site-credentials.key")
    site_key.create(tmp_path / "k" / "site-credentials.key")
    act = make_pending(store)
    assert store.get(act, OTHER) is None and store.get(act, OWNER)["state"] == "pending"
    with pytest.raises(PendingError) as stranger:
        store.confirm(act, OTHER)
    assert stranger.value.status == 404
    with pytest.raises(PendingError):
        store.answer(act, OWNER, "x")  # an act cannot be answered
    store.confirm(act, OWNER)
    with pytest.raises(PendingError) as twice:
        store.confirm(act, OWNER)
    assert twice.value.code == "pending_action_not_open" and store.get(act)["state"] == "confirmed"
    with pytest.raises(PendingError):
        store.cancel(act, OWNER)  # a decided action cannot be cancelled
    assert store.screenshot(act, OWNER) == b"\x89PNG-fake" and store.screenshot(act, OTHER) is None
    view = pending_view(store.get(act, OWNER))
    assert (
        view["form_fields"][1] == {"name": "pw", "type": "password", "state": "filled"}
        and "spec" not in view
        and "fingerprint" not in view
    )
    ask = make_pending(store, "ask_user")
    with pytest.raises(PendingError):
        store.confirm(ask, OWNER)
    with pytest.raises(PendingError):
        store.answer(ask, OWNER, "")
    store.answer(ask, OWNER, CODE)
    with psycopg.connect(dst) as c:
        row = c.execute(
            "SELECT input_nonce, input_ciphertext, input_length, state FROM platform_browser.pending_action WHERE id=%s",
            (ask,),
        ).fetchone()
    assert CODE.encode() not in bytes(row[1]) and row[2] == len(CODE) and row[3] == "answered"
    assert CODE not in repr(pending_view(store.get(ask, OWNER)))
    assert store.take_input(ask, OTHER) is None
    assert store.take_input(ask, OWNER) == CODE
    assert store.take_input(ask, OWNER) is None  # erased on first use
    with psycopg.connect(dst) as c:
        assert c.execute(
            "SELECT input_ciphertext FROM platform_browser.pending_action WHERE id=%s", (ask,)
        ).fetchone() == (None,)
    cancelled = make_pending(store)
    store.cancel(cancelled, OWNER)
    assert store.get(cancelled)["state"] == "cancelled"
    open_one = make_pending(store)
    assert (
        store.invalidate_conversation(CONVERSATION) >= 1
        and store.get(open_one)["state"] == "invalidated"
        and store.get(open_one)["reason"] == "context_reclaimed"
    )
    assert (
        store.get(act)["state"] == "invalidated"
    )  # a confirmed but not yet executed action goes too
    assert store.get(cancelled)["state"] == "cancelled"  # finished ones keep their state


@pg
def test_the_pending_api_exposes_decisions_without_internals(
    databases: tuple[str, str], tmp_path: Path
) -> None:  # noqa: F811
    from fastapi import HTTPException

    _src, dst = databases
    prepare(dst)
    key = tmp_path / "k" / "site-credentials.key"
    site_key.create(key)
    store = PendingActions(dst, key)
    request, mine, theirs = (
        fake_request(browser_pending=store),
        FakeAccess(OWNER),
        FakeAccess(OTHER),
    )
    act, ask = make_pending(store), make_pending(store, "ask_user")
    assert read_pending(act, request, mine)["state"] == "pending"
    with pytest.raises(HTTPException) as foreign:
        read_pending(act, request, theirs)
    assert foreign.value.status_code == 404
    with pytest.raises(HTTPException) as denied:
        confirm_pending(act, request, theirs)
    assert denied.value.status_code == 404
    assert confirm_pending(act, request, mine)["state"] == "confirmed"
    with pytest.raises(HTTPException) as again:
        confirm_pending(act, request, mine)
    assert again.value.status_code == 409
    answered = answer_pending(ask, AnswerBody(text=CODE), request, mine)
    assert (
        answered["state"] == "answered"
        and answered["input_length"] == len(CODE)
        and CODE not in repr(answered)
    )
    gone = make_pending(store)
    assert cancel_pending(gone, request, mine)["state"] == "cancelled"
    with pytest.raises(HTTPException) as nostore:
        read_pending(act, fake_request(), mine)
    assert nostore.value.status_code == 503


# -- tool layer with fakes (no browser) -------------------------------------------------------
class Mem:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def record(self, step: dict[str, Any]) -> None:
        self.rows.append(step)


class FakeSessions:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []

    def login(self, *args: Any) -> dict[str, Any]:
        self.calls.append(("login", args))
        return {
            "url": "https://mail.example.com/login",
            "title": "Login",
            "elements": [],
            "text": "",
            "blocked_requests": 0,
            "screenshot": b"\x89PNG-masked",
        }

    url = "https://pages.example.test/"
    form_action = "https://pages.example.test/submit"
    password_state = "filled"

    def describe(self, conversation: Any, ref: int) -> dict[str, Any]:
        self.calls.append(("describe", (ref,)))
        return {
            "url": self.url,
            "label": 'button "Go"',
            "fields": [{"name": "pw", "type": "password", "state": self.password_state}],
            "fingerprint": {"x": 1},
            "identity": {"tag": "input", "type": "text", "form_action": self.form_action},
            "screenshot": b"\x89PNG-d",
        }

    def act(self, *args: Any, **kw: Any) -> Any:
        raise AssertionError("an action must never run inside the tool call")

    def fill_secret(self, *args: Any, **kw: Any) -> Any:
        raise AssertionError("input must never be typed inside the tool call")


class FakeAccounts:
    def __init__(self) -> None:
        self.owned = {"a1": ("邮箱", "mail.example.com")}

    def list(self, owner: Any) -> list[dict[str, Any]]:
        return [
            {
                "id": k,
                "label": v[0],
                "site": v[1],
                "updated_at": "t",
                "username": "LEAK",
                "password": "LEAK",
            }
            for k, v in self.owned.items()
        ]

    def reveal(self, owner: Any, identity: uuid.UUID) -> Any:
        if str(identity) != str(uuid.UUID(int=1)):
            raise SiteAccountError("site_account_not_found", 404)
        return type(
            "A",
            (),
            {
                "label": "邮箱",
                "site": "mail.example.com",
                "username": USERNAME,
                "password": PASSWORD,
            },
        )()


class FakePending:
    def __init__(self) -> None:
        self.created: list[dict[str, Any]] = []

    def create(self, **kw: Any) -> uuid.UUID:
        self.created.append(kw)
        return uuid.UUID(int=len(self.created))


class FakeUploads:
    def exists(self, conversation: Any, owner: Any, attachment: str) -> bool:
        return attachment == "00000000-0000-0000-0000-0000000000aa"


def tool_ids() -> dict[str, Any]:
    return dict(
        conversation_id=uuid.uuid4(), turn_id=uuid.uuid4(), run_id=uuid.uuid4(), owner_id=OWNER
    )


def d2_tools() -> tuple[BrowserTools, FakeSessions, Mem, FakePending]:
    sessions, ledger, pending = FakeSessions(), Mem(), FakePending()
    return (
        BrowserTools(sessions, ledger, FakeAccounts(), pending, FakeUploads()),
        sessions,
        ledger,
        pending,
    )


def test_login_results_ledger_and_logs_carry_no_credential_bytes(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    tools, sessions, ledger, _ = d2_tools()
    result = tools.run(
        "browser_login",
        {"account_id": str(uuid.UUID(int=1)), "username_ref": 1, "password_ref": 2},
        **tool_ids(),
    )
    assert sessions.calls[0][1][3:] == (
        "mail.example.com",
        USERNAME,
        PASSWORD,
    )  # only the page layer receives them
    everything = repr(result) + repr(ledger.rows) + caplog.text
    assert USERNAME not in everything and PASSWORD not in everything
    assert (
        result["login_fields_filled"] is True
        and result["submitted"] is False
        and result["account"] == "邮箱"
    )
    assert (
        ledger.rows[0]["action"] == "填入账号「邮箱」（站点 mail.example.com）"
        and ledger.rows[0]["tool_name"] == "browser_login"
    )
    listed = tools.run("browser_accounts", {}, **tool_ids())
    assert listed == {
        "accounts": [{"id": "a1", "label": "邮箱", "site": "mail.example.com"}]
    } and "LEAK" not in repr(listed)
    for bad in (
        {"account_id": "nope", "username_ref": 1, "password_ref": 2},
        {"account_id": str(uuid.UUID(int=2)), "username_ref": 1, "password_ref": 2},
        {
            "account_id": str(uuid.UUID(int=1)),
            "username_ref": 1,
            "password_ref": 2,
            "password": "x",
        },
    ):
        with pytest.raises(AgentError):
            tools.run("browser_login", bad, **tool_ids())
    assert all(r["outcome"] == "error" for r in ledger.rows[2:]) and PASSWORD not in repr(
        ledger.rows
    )


def test_act_and_ask_user_only_create_pending_confirmations() -> None:
    tools, sessions, ledger, pending = d2_tools()
    act = tools.run("browser_act", {"ref": 3, "action": "submit"}, **tool_ids())
    assert (
        act["pending_confirmation"] is True
        and "停止" in act["message"]
        and pending.created[0]["kind"] == "act"
    )
    assert pending.created[0]["form_fields"] == [
        {"name": "pw", "type": "password", "state": "filled"}
    ]
    assert (
        tools.run("browser_act", {"ref": 3, "action": "select", "value": "B"}, **tool_ids())[
            "pending_confirmation"
        ]
        is True
    )
    assert pending.created[1]["action"] == "选择下拉项「B」"
    upload = tools.run(
        "browser_act",
        {"ref": 3, "action": "upload", "attachment_id": "00000000-0000-0000-0000-0000000000aa"},
        **tool_ids(),
    )
    assert upload["pending_confirmation"] is True and pending.created[2]["spec"][
        "attachment_id"
    ].endswith("aa")
    for bad in (
        {"ref": 3, "action": "upload", "attachment_id": "00000000-0000-0000-0000-0000000000bb"},
        {"ref": 3, "action": "upload"},
        {"ref": 3, "action": "click", "attachment_id": "x"},
        {"ref": 3, "action": "select"},
        {"ref": 3, "action": "click", "value": "x"},
        {"ref": 3, "action": "drag"},
        {"ref": "3", "action": "click"},
        {"ref": 3, "action": "click", "extra": 1},
    ):
        with pytest.raises(AgentError):
            tools.run("browser_act", bad, **tool_ids())
    asked = tools.run("browser_ask_user", {"ref": 4, "prompt": "请输入短信验证码"}, **tool_ids())
    assert (
        asked["pending_input"] is True
        and "不会提供给你" in asked["message"]
        and pending.created[3]["kind"] == "ask_user"
        and pending.created[3]["prompt"] == "请输入短信验证码"
    )
    with pytest.raises(AgentError):
        tools.run("browser_ask_user", {"ref": 4, "prompt": ""}, **tool_ids())
    assert {r["tool_name"] for r in ledger.rows} >= {"browser_act", "browser_ask_user"}
    assert not any(c[0] in ("act", "fill_secret") for c in sessions.calls)
    assert BrowserTools(sessions, ledger).__class__ is BrowserTools
    with pytest.raises(AgentError):
        BrowserTools(sessions, ledger).run(
            "browser_act", {"ref": 1, "action": "click"}, **tool_ids()
        )  # no confirmation store
    assert set(D2_TOOL_NAMES) == {
        "browser_accounts",
        "browser_login",
        "browser_act",
        "browser_handoff",
        "browser_ask_user",
        "browser_plan",
    }


# -- the real sandbox: lifecycle, no early submit, fingerprints, uploads, secure input --------
FORM = """<html><title>Form</title><body>
<form id=f method=post action="https://pages.example.test/submit"><input name=q placeholder=Query><input type=password name=pw placeholder=Pass>
<select name=s><option value=a>A</option><option value=b>B</option></select><input type=file name=up>
<button type=submit>Send</button></form><input name=code placeholder=Code><input type=checkbox name=c></body></html>"""
LOGIN = """<html><title>Login</title><body><input name=user placeholder=User><input type=password name=pass placeholder=Pass><input name=extra placeholder=Extra></body></html>"""


class Server:
    def __init__(self) -> None:
        self.posts: list[tuple[str, str]] = []

    def configure(self, context: Any) -> None:
        def fulfill(route: Any) -> None:
            request = route.request
            if request.method == "POST":
                self.posts.append((request.url, request.post_data or ""))
                route.fulfill(
                    status=200, content_type="text/html", body="<title>Done</title><p>posted</p>"
                )
            elif "/login" in request.url:
                route.fulfill(status=200, content_type="text/html", body=LOGIN)
            else:
                route.fulfill(status=200, content_type="text/html", body=FORM)

        context.route("**/*", fulfill)


class Uploads:
    def fetch(
        self, conversation: Any, owner: Any, attachment: str
    ) -> tuple[str, str, bytes] | None:
        return (
            ("notes.txt", "text/plain", b"hello upload")
            if attachment == "00000000-0000-0000-0000-0000000000aa" and conversation == CONVERSATION
            else None
        )

    def exists(self, conversation: Any, owner: Any, attachment: str) -> bool:
        return self.fetch(conversation, owner, attachment) is not None


class World:
    def __init__(self, dst: str, tmp_path: Path) -> None:
        prepare(dst)
        self.dst, self.server, self.ledger = dst, Server(), Mem()
        key = tmp_path / "k" / "site-credentials.key"
        if not key.exists():
            site_key.create(key)
        self.pending = PendingActions(dst, key)
        self.accounts = SiteAccountStore(dst, key)
        self.sessions = BrowserSessions(
            ENDPOINT,
            resolver=lambda host: ["93.184.216.34"],
            configure=self.server.configure,
            on_close=self.pending.invalidate_conversation,
        )
        self.tools = BrowserTools(
            self.sessions, self.ledger, self.accounts, self.pending, Uploads()
        )
        self.worker = BrowserActionWorker(self.sessions, self.pending, self.ledger, Uploads())

    def run(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        return self.tools.run(
            name,
            args,
            conversation_id=CONVERSATION,
            turn_id=uuid.uuid4(),
            run_id=uuid.uuid4(),
            owner_id=OWNER,
        )

    def refs(self, snapshot: dict[str, Any]) -> dict[str, int]:
        return {
            (e.get("name") or e.get("type") or e["role"]): e["ref"] for e in snapshot["elements"]
        }

    def page_value(self, ref: int, script: str = "el => el.value") -> Any:
        def read() -> Any:
            session = self.sessions._sessions[CONVERSATION]
            element, _frame = self.sessions._locate(session, ref)
            return element.evaluate(script)

        return self.sessions._runner.call(read)

    def close(self) -> None:
        self.sessions.shutdown()


@pytest.fixture
def world(databases: tuple[str, str], tmp_path: Path) -> Any:  # noqa: F811
    built = World(databases[1], tmp_path)
    yield built
    built.close()


def open_form(world: World) -> dict[str, int]:
    world.run("browser_open", {"url": "https://pages.example.test/"})
    read = world.sessions.read(CONVERSATION)
    found = {e["name"] or e["type"] or e["tag"]: e["ref"] for e in read["elements"]}
    found["select"] = next(e["ref"] for e in read["elements"] if e["tag"] == "select")
    found["file"] = next(e["ref"] for e in read["elements"] if e["type"] == "file")
    return found


@pg
@sandbox
def test_submit_happens_only_after_confirmation_and_the_card_masks_passwords(world: World) -> None:
    refs = open_form(world)
    world.run("browser_type", {"ref": refs["Query"], "text": "hello"})
    world.sessions.type_text(
        CONVERSATION, refs["Pass"], PASSWORD
    )  # a password the user has typed earlier
    result = world.run("browser_act", {"ref": refs["Send"], "action": "submit"})
    pending = uuid.UUID(result["pending_id"])
    assert (
        world.server.posts == [] and world.worker.run_once() == 0
    )  # nothing runs before the user decides
    view = world.pending.get(pending, OWNER)
    fields = {f["name"]: f for f in view["form_fields"]}
    assert fields["q"]["value"] == "hello" and fields["pw"] == {
        "name": "pw",
        "type": "password",
        "state": "filled",
    }
    assert (
        PASSWORD not in repr(view)
        and PASSWORD not in repr(world.ledger.rows)
        and PASSWORD not in repr(result)
    )
    assert view["screenshot_id"] is not None and view["target"].startswith("button")
    world.pending.confirm(pending, OWNER)
    assert world.server.posts == []  # confirming only records the decision
    assert world.worker.run_once() == 1
    assert len(world.server.posts) == 1 and "q=hello" in world.server.posts[0][1]
    done = world.pending.get(pending, OWNER)
    assert done["state"] == "executed", done["reason"] and done["outcome_screenshot_id"] is not None
    assert world.worker.run_once() == 0 and len(world.server.posts) == 1  # one execution only
    assert any(
        r["tool_name"] == "browser_act" and r["action"].startswith("已执行")
        for r in world.ledger.rows
    )


@pg
@sandbox
def test_cancel_and_a_changed_page_never_submit(world: World) -> None:
    refs = open_form(world)
    cancelled = uuid.UUID(
        world.run("browser_act", {"ref": refs["Send"], "action": "submit"})["pending_id"]
    )
    world.pending.cancel(cancelled, OWNER)
    assert world.worker.run_once() == 0 and world.pending.get(cancelled)["state"] == "cancelled"
    changed = uuid.UUID(
        world.run("browser_act", {"ref": refs["Send"], "action": "submit"})["pending_id"]
    )
    world.sessions.type_text(
        CONVERSATION, refs["Query"], "changed after the card was shown"
    )  # the form changed
    world.pending.confirm(changed, OWNER)
    assert world.worker.run_once() == 1
    row = world.pending.get(changed)
    assert (
        row["state"] == "invalidated"
        and row["reason"] == "page_changed"
        and world.server.posts == []
    )
    moved = uuid.UUID(
        world.run("browser_act", {"ref": refs["Send"], "action": "click"})["pending_id"]
    )
    world.run(
        "browser_open", {"url": "https://pages.example.test/other"}
    )  # a different page (refs are renumbered)
    world.sessions.read(CONVERSATION)
    world.pending.confirm(moved, OWNER)
    world.worker.run_once()
    assert (
        world.pending.get(moved)["state"] in ("invalidated", "failed") and world.server.posts == []
    )


@pg
@sandbox
def test_a_reclaimed_context_invalidates_pending_actions(world: World) -> None:
    refs = open_form(world)
    waiting = uuid.UUID(
        world.run("browser_act", {"ref": refs["Send"], "action": "submit"})["pending_id"]
    )
    confirmed = uuid.UUID(
        world.run("browser_act", {"ref": refs["Send"], "action": "click"})["pending_id"]
    )
    world.pending.confirm(confirmed, OWNER)
    world.sessions.end(CONVERSATION)  # idle reclaim and conversation end go through the same close
    for identity in (waiting, confirmed):
        assert (
            world.pending.get(identity)["state"] == "invalidated"
            and world.pending.get(identity)["reason"] == "context_reclaimed"
        )
    with pytest.raises(PendingError):
        world.pending.confirm(waiting, OWNER)
    world.run("browser_open", {"url": "https://pages.example.test/"})
    late = uuid.UUID(world.run("browser_act", {"ref": 1, "action": "click"})["pending_id"])
    world.pending.confirm(late, OWNER)
    world.sessions.end(CONVERSATION)
    assert (
        world.worker.run_once() == 0
        and world.pending.get(late)["state"] == "invalidated"
        and world.server.posts == []
    )


@pg
@sandbox
def test_select_upload_and_press_enter_run_only_after_confirmation(world: World) -> None:
    refs = open_form(world)
    pick = uuid.UUID(
        world.run("browser_act", {"ref": refs["select"], "action": "select", "value": "b"})[
            "pending_id"
        ]
    )
    assert world.page_value(refs["select"]) == "a"
    world.pending.confirm(pick, OWNER)
    world.worker.run_once()
    assert (
        world.pending.get(pick)["state"] == "executed" and world.page_value(refs["select"]) == "b"
    )
    upload = uuid.UUID(
        world.run(
            "browser_act",
            {
                "ref": refs["file"],
                "action": "upload",
                "attachment_id": "00000000-0000-0000-0000-0000000000aa",
            },
        )["pending_id"]
    )
    assert world.page_value(refs["file"], "el => el.files.length") == 0
    world.pending.confirm(upload, OWNER)
    world.worker.run_once()
    assert world.page_value(refs["file"], "el => el.files[0].name") == "notes.txt"
    with pytest.raises(AgentError):  # an attachment of another conversation is refused at creation
        world.run(
            "browser_act",
            {
                "ref": refs["file"],
                "action": "upload",
                "attachment_id": "00000000-0000-0000-0000-0000000000bb",
            },
        )
    enter = uuid.UUID(
        world.run("browser_act", {"ref": refs["Query"], "action": "press_enter"})["pending_id"]
    )
    assert world.server.posts == []
    world.pending.confirm(enter, OWNER)
    world.worker.run_once()
    assert (
        len(world.server.posts) == 1
    )  # Enter in the field submitted the form, once, after the confirmation


@pg
@sandbox
def test_secure_input_is_typed_by_the_platform_and_never_reaches_the_model(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    refs = open_form(world)
    asked = world.run("browser_ask_user", {"ref": refs["Code"], "prompt": "请输入短信验证码"})
    pending = uuid.UUID(asked["pending_id"])
    assert world.page_value(refs["Code"]) == "" and "不会提供给你" in asked["message"]
    assert world.worker.run_once() == 0  # nothing happens until the user answers
    world.pending.answer(pending, OWNER, CODE)
    with psycopg.connect(world.dst) as c:
        assert CODE.encode() not in bytes(
            c.execute(
                "SELECT input_ciphertext FROM platform_browser.pending_action WHERE id=%s",
                (pending,),
            ).fetchone()[0]
        )
    assert world.worker.run_once() == 1
    assert world.page_value(refs["Code"]) == CODE  # typed into the page by the platform
    row = world.pending.get(pending, OWNER)
    assert row["state"] == "executed" and row["outcome_screenshot_id"] is None
    with psycopg.connect(world.dst) as c:
        assert c.execute(
            "SELECT input_ciphertext, input_nonce FROM platform_browser.pending_action WHERE id=%s",
            (pending,),
        ).fetchone() == (None, None)
    follow_up = world.sessions.read(CONVERSATION)
    snapshot_text = repr(world.tools._for_model(follow_up, False))
    sweep = (
        snapshot_text
        + repr(world.ledger.rows)
        + repr(asked)
        + repr(pending_view(row))
        + caplog.text
    )
    assert CODE not in sweep  # not in any result for the model, the ledger, the view or the logs
    assert any(
        r["tool_name"] == "browser_ask_user"
        and "内容不记录" in r["action"]
        and "6 个字符" in r["action"]
        for r in world.ledger.rows
    )
    with pytest.raises(AgentError):  # a checkbox is not a place for typed input
        world.run(
            "browser_ask_user",
            {"ref": refs["c"] if "c" in refs else refs["checkbox"], "prompt": "x"},
        )


@pg
@sandbox
def test_login_fills_only_on_the_account_site_into_a_password_field(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    account = world.accounts.create(OWNER, "工作邮箱", "example.com", USERNAME, PASSWORD)
    stranger = world.accounts.create(OTHER, "别人的", "pages.example.test", "eve", "evepw")
    world.run("browser_open", {"url": "https://pages.example.test/login"})
    refs = world.refs(world.sessions.read(CONVERSATION))
    args = {"account_id": account["id"], "username_ref": refs["User"], "password_ref": refs["Pass"]}
    with pytest.raises(AgentError) as wrong_site:  # pages.example.test is not under example.com
        world.run("browser_login", args)
    assert "login_site_mismatch" in str(wrong_site.value) and world.page_value(refs["User"]) == ""
    ok = world.accounts.create(OWNER, "测试站", "example.test", USERNAME, PASSWORD)
    good = {"account_id": ok["id"], "username_ref": refs["User"], "password_ref": refs["Pass"]}
    with pytest.raises(AgentError) as not_password:
        world.run("browser_login", good | {"password_ref": refs["Extra"]})
    assert (
        "not_a_password_field" in str(not_password.value) and world.page_value(refs["User"]) == ""
    )
    with pytest.raises(AgentError):
        world.run("browser_login", good | {"password_ref": refs["User"]})
    with pytest.raises(AgentError):  # another user's account id
        world.run("browser_login", good | {"account_id": stranger["id"]})
    result = world.run("browser_login", good)
    assert world.page_value(refs["User"]) == USERNAME and world.page_value(refs["Pass"]) == PASSWORD
    assert (
        world.page_value(refs["Pass"], "el => el.type") == "password" and world.server.posts == []
    )  # filled, never submitted
    sweep = (
        repr(result)
        + repr(world.ledger.rows)
        + caplog.text
        + repr(world.sessions.read(CONVERSATION)["text"])
    )
    assert PASSWORD not in sweep and USERNAME not in sweep
    row = [
        r for r in world.ledger.rows if r["tool_name"] == "browser_login" and r["outcome"] == "ok"
    ][0]
    assert (
        row["action"] == "填入账号「测试站」（站点 example.test）"
        and row["screenshot"][:4] == b"\x89PNG"
    )
    inner = world.page_value(refs["Pass"], "el => document.body.innerText")
    assert PASSWORD not in inner  # the page text never shows the password; the field renders masked


def test_a_filled_password_form_is_never_submitted_over_http() -> None:
    tools, sessions, ledger, pending = d2_tools()
    for url, action in (
        ("http://pages.example.test/", "https://pages.example.test/submit"),
        ("https://pages.example.test/", "http://pages.example.test/submit"),
    ):
        sessions.url, sessions.form_action = url, action
        for act in ("submit", "click", "press_enter"):
            with pytest.raises(AgentError) as refused:
                tools.run("browser_act", {"ref": 3, "action": act}, **tool_ids())
            assert "insecure_password_form" in str(refused.value)
    assert pending.created == [] and ledger.rows[-1]["error_code"] == "insecure_password_form"
    sessions.url, sessions.form_action = (
        "http://pages.example.test/",
        "http://pages.example.test/submit",
    )
    sessions.password_state = "empty"  # no password in the form: an ordinary confirmation
    assert (
        tools.run("browser_act", {"ref": 3, "action": "submit"}, **tool_ids())[
            "pending_confirmation"
        ]
        is True
    )
    sessions.password_state = "filled"
    assert (
        tools.run("browser_act", {"ref": 3, "action": "select", "value": "b"}, **tool_ids())[
            "pending_confirmation"
        ]
        is True
    )  # selecting submits nothing
    sessions.url, sessions.form_action = (
        "https://pages.example.test/",
        "https://pages.example.test/submit",
    )
    assert (
        tools.run("browser_act", {"ref": 3, "action": "submit"}, **tool_ids())[
            "pending_confirmation"
        ]
        is True
    )
    sessions.form_action = ""  # an element outside any form
    assert (
        tools.run("browser_act", {"ref": 3, "action": "click"}, **tool_ids())[
            "pending_confirmation"
        ]
        is True
    )


def open_form_at(world: World, url: str) -> dict[str, int]:
    world.run("browser_open", {"url": url})
    read = world.sessions.read(CONVERSATION)
    return {e["name"] or e["type"] or e["tag"]: e["ref"] for e in read["elements"]}


@pg
@sandbox
def test_login_and_password_form_submission_are_refused_on_plain_http(world: World) -> None:
    account = world.accounts.create(OWNER, "测试站", "example.test", USERNAME, PASSWORD)
    world.run("browser_open", {"url": "http://pages.example.test/login"})
    refs = world.refs(world.sessions.read(CONVERSATION))
    args = {"account_id": account["id"], "username_ref": refs["User"], "password_ref": refs["Pass"]}
    with pytest.raises(AgentError) as refused:
        world.run("browser_login", args)
    assert "login_requires_https" in str(refused.value)
    assert (
        world.page_value(refs["User"]) == "" and world.page_value(refs["Pass"]) == ""
    )  # nothing was filled
    world.run("browser_open", {"url": "https://pages.example.test/login"})
    refs = world.refs(world.sessions.read(CONVERSATION))
    world.run(
        "browser_login", {**args, "username_ref": refs["User"], "password_ref": refs["Pass"]}
    )  # https is fine
    plain = open_form_at(world, "http://pages.example.test/")
    world.sessions.type_text(CONVERSATION, plain["Pass"], PASSWORD)
    with pytest.raises(AgentError) as insecure_page:
        world.run("browser_act", {"ref": plain["Send"], "action": "submit"})
    assert "insecure_password_form" in str(insecure_page.value) and world.server.posts == []
    secure = open_form_at(world, "https://pages.example.test/")
    world.sessions.type_text(CONVERSATION, secure["Pass"], PASSWORD)
    assert (
        world.run("browser_act", {"ref": secure["Send"], "action": "submit"})[
            "pending_confirmation"
        ]
        is True
    )


FRAMED = """<html><title>Framed</title><body><h1>Mail</h1><a href="https://pages.example.test/x">Top link</a>
<iframe src="https://login.example.test/frame" width=400 height=300></iframe>
<iframe src="https://other.test/frame" width=400 height=300></iframe>
<iframe src="http://login.example.test/plain" width=400 height=100></iframe></body></html>"""
FRAME_LOGIN = """<html><body><input name=user placeholder=FrameUser><input type=password name=pass placeholder=FramePass><button>FrameGo</button></body></html>"""


def frame_world(world: World) -> None:
    def fulfill(route: Any) -> None:
        url = route.request.url
        if url.startswith("https://pages.example.test/framed"):
            route.fulfill(status=200, content_type="text/html", body=FRAMED)
        elif "/frame" in url or "/plain" in url:
            route.fulfill(status=200, content_type="text/html", body=FRAME_LOGIN)
        else:
            route.fulfill(status=200, content_type="text/html", body=FORM)

    world.sessions._configure = lambda context: context.route("**/*", fulfill)


@pg
@sandbox
def test_elements_inside_frames_are_listed_with_one_numbering_and_usable(world: World) -> None:
    frame_world(world)
    world.run("browser_open", {"url": "https://pages.example.test/framed"})
    elements = world.sessions.read(CONVERSATION)["elements"]
    refs = [e["ref"] for e in elements]
    assert refs == sorted(set(refs)) and len(refs) == len(set(refs))  # one numbering across frames
    framed = [e for e in elements if e.get("frame")]
    assert {e["frame"] for e in framed} >= {"login.example.test", "other.test"}
    assert any(e["name"] == "Top link" and not e.get("frame") for e in elements)
    model_view = world.tools._for_model(world.sessions.read(CONVERSATION), False)
    assert any(e.get("frame") == "login.example.test" for e in model_view["elements"])
    user = next(
        e["ref"] for e in framed if e["name"] == "FrameUser" and e["frame"] == "login.example.test"
    )
    world.run("browser_type", {"ref": user, "text": "typed in a frame"})
    assert world.page_value(user) == "typed in a frame"
    described = world.sessions.describe(CONVERSATION, user)
    assert described["identity"]["frame_url"] == "https://login.example.test/frame"


@pg
@sandbox
def test_login_into_a_frame_needs_an_https_frame_on_the_account_site(
    world: World, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG)
    frame_world(world)
    account = world.accounts.create(OWNER, "框架站", "example.test", USERNAME, PASSWORD)
    world.run("browser_open", {"url": "https://pages.example.test/framed"})
    elements = world.sessions.read(CONVERSATION)["elements"]

    def pair(host: str, scheme_hint: str = "") -> tuple[int, int]:
        mine = [e for e in elements if e.get("frame") == host]
        return next(e["ref"] for e in mine if e["name"] == "FrameUser"), next(
            e["ref"] for e in mine if e["name"] == "FramePass"
        )

    user, password = pair("login.example.test")
    plain = [e for e in elements if e.get("frame") == "login.example.test"]
    args = {"account_id": account["id"], "username_ref": user, "password_ref": password}
    world.run("browser_login", args)  # a cross-origin but same-site https frame is filled
    assert (
        world.page_value(user) == USERNAME
        and world.page_value(password) == PASSWORD
        and world.server.posts == []
    )
    other_user, other_pass = pair("other.test")
    with pytest.raises(AgentError) as foreign:  # a frame of another site never gets the credentials
        world.run("browser_login", {**args, "username_ref": other_user, "password_ref": other_pass})
    assert "login_site_mismatch" in str(foreign.value) and world.page_value(other_user) == ""
    with pytest.raises(AgentError) as mixed:  # one field in a foreign frame is as bad
        world.run("browser_login", {**args, "password_ref": other_pass})
    assert "login_site_mismatch" in str(mixed.value)
    assert PASSWORD not in repr(world.ledger.rows) + caplog.text and len(plain) >= 3


LOGIN_FORM = """<html><title>Login</title><body><form method=post action="https://pages.example.test/submit"><input name=user placeholder=User><input type=password name=pass placeholder=Pass><button type=submit>Go</button></form></body></html>"""


@pg
@sandbox
def test_a_filled_account_is_shown_as_filled_in_pending_actions(world: World) -> None:
    def fulfill(route: Any) -> None:
        route.fulfill(status=200, content_type="text/html", body=LOGIN_FORM)

    world.sessions._configure = lambda context: context.route("**/*", fulfill)
    account = world.accounts.create(OWNER, "测试站", "example.test", USERNAME, PASSWORD)
    world.run("browser_open", {"url": "https://pages.example.test/login"})
    refs = {e["name"]: e["ref"] for e in world.sessions.read(CONVERSATION)["elements"]}
    world.run(
        "browser_login",
        {"account_id": account["id"], "username_ref": refs["User"], "password_ref": refs["Pass"]},
    )
    made = world.run("browser_act", {"ref": refs["Go"], "action": "click"})
    view = world.pending.get(uuid.UUID(made["pending_id"]), OWNER)
    fields = {f["name"]: f for f in view["form_fields"]}
    assert (
        fields["user"] == {"name": "user", "type": "text", "state": "filled"}
        and fields["pass"]["state"] == "filled"
    )
    assert USERNAME not in repr(view) and PASSWORD not in repr(view)
    world.sessions.type_text(
        CONVERSATION, refs["User"], "someone-else"
    )  # a different value is shown as typed
    again = world.run("browser_act", {"ref": refs["Go"], "action": "click"})
    shown = {
        f["name"]: f
        for f in world.pending.get(uuid.UUID(again["pending_id"]), OWNER)["form_fields"]
    }
    assert shown["user"]["value"] == "someone-else"


def test_an_explicit_site_key_file_wins_over_the_walk_up_and_a_missing_one_means_none(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    key = tmp_path / "secrets" / "site.key"
    key.parent.mkdir()
    key.write_text("x")
    monkeypatch.setenv(site_key.ENVIRONMENT_FILE, str(key))
    assert site_key.discover() == key
    monkeypatch.setenv(site_key.ENVIRONMENT_FILE, str(tmp_path / "missing"))
    assert site_key.discover() is None
    monkeypatch.delenv(site_key.ENVIRONMENT_FILE)
    assert site_key.discover(tmp_path / "nowhere") is None
