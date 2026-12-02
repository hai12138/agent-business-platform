# ruff: noqa: E501
"""Browser sessions and tools against the real sandbox container (skipped when it is not up),
plus tool-level behaviour with a fake page layer."""

from __future__ import annotations

import contextlib
import socket
import time
import uuid
from typing import Any

import pytest

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.browser.session import BrowserError, BrowserSessions
from agent_platform_api.browser.tools import (
    BROWSER_TOOL_NAMES,
    UNTRUSTED_NOTICE,
    BrowserTools,
    browser_tools,
)

ENDPOINT = "ws://127.0.0.1:19460/"
PAGE = """<html><title>Home</title><body><h1>Hello</h1><a href="/next">Next</a><a href="http://127.0.0.1:9/x">Local</a>
<input name=q placeholder=Search><button onclick="document.title='clicked'">Go</button>
<form onsubmit="document.title='submitted';return false"><input name=f placeholder=Form></form>
<script>
window.events=[];document.addEventListener('keydown',e=>window.events.push('key:'+e.key));document.addEventListener('submit',()=>window.events.push('submit'));
Promise.allSettled([fetch('http://127.0.0.1:9/a'),fetch('http://10.1.2.3/a'),fetch('http://192.168.0.9/a'),fetch('http://host.docker.internal/a'),fetch('http://[::1]/a'),fetch('http://2130706433/a')]).then(r=>{document.title+=' fetched:'+r.filter(x=>x.status==='fulfilled').length});
try{new WebSocket('ws://127.0.0.1:9/ws').onopen=()=>{document.title+=' wsopen'}}catch(e){}
</script></body></html>"""


def _sandbox_up() -> bool:
    try:
        with socket.create_connection(("127.0.0.1", 19460), timeout=1):
            return True
    except OSError:
        return False


sandbox = pytest.mark.skipif(not _sandbox_up(), reason="browser sandbox container not running")


def configure(context: Any) -> None:
    def fulfill(route: Any) -> None:
        url = route.request.url
        if url.startswith("https://pages.example.test/redirect"):
            route.fulfill(status=302, headers={"location": "http://10.0.0.7/secret"})
        elif url.startswith("https://pages.example.test/js-redirect"):
            route.fulfill(
                status=200,
                content_type="text/html",
                body="<title>js</title><script>setTimeout(() => { location.href = 'http://10.0.0.7/secret' }, 50)</script>",
            )
        elif url.startswith("https://pages.example.test/next"):
            route.fulfill(
                status=200, content_type="text/html", body="<title>Next page</title><p>next</p>"
            )
        elif url.startswith("https://pages.example.test/"):
            route.fulfill(status=200, content_type="text/html", body=PAGE)
        else:
            route.fulfill(status=200, body="reachable")

    context.route("**/*", fulfill)


class Ledger:
    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []

    def record(self, step: dict[str, Any]) -> None:
        self.rows.append(step)


@pytest.fixture
def sessions() -> Any:
    manager = BrowserSessions(
        ENDPOINT, resolver=lambda host: ["93.184.216.34"], configure=configure, idle_seconds=1800
    )
    yield manager
    manager.shutdown()


@sandbox
def test_open_read_follow_scroll_type_against_the_real_sandbox(sessions: BrowserSessions) -> None:
    conversation = uuid.uuid4()
    opened = sessions.open(conversation, "https://pages.example.test/")
    assert opened["title"].startswith("Home") and opened["url"] == "https://pages.example.test/"
    roles = {e["ref"]: (e["tag"], e["name"]) for e in opened["elements"]}
    assert (
        roles[1] == ("a", "Next")
        and roles[3] == ("input", "Search")
        and opened["screenshot"][:4] == b"\x89PNG"
    )
    assert sessions.follow_link(conversation, 1)["title"] == "Next page"
    sessions.open(conversation, "https://pages.example.test/")
    sessions.scroll(conversation, "bottom")
    typed = sessions.type_text(conversation, 3, "hello")
    assert typed["elements"][2]["tag"] == "input"


@sandbox
def test_type_only_fills_and_never_presses_or_submits(sessions: BrowserSessions) -> None:
    conversation = uuid.uuid4()
    sessions.open(conversation, "https://pages.example.test/")
    snapshot = sessions.type_text(
        conversation, 5, "no submit\n"
    )  # a newline in the text is still only text
    assert "submitted" not in snapshot["title"] and "clicked" not in snapshot["title"]
    session = sessions._sessions[conversation]
    events = sessions._runner.call(lambda: session.page.evaluate("window.events"))
    assert not any(e.startswith("key:Enter") or e == "submit" for e in events)
    assert (
        sessions._runner.call(lambda: session.page.locator('[data-agent-ref="5"]').input_value())
        == "no submit"
    )


@sandbox
def test_follow_link_only_follows_web_links_and_checks_the_target(
    sessions: BrowserSessions,
) -> None:
    conversation = uuid.uuid4()
    sessions.open(conversation, "https://pages.example.test/")
    with pytest.raises(BrowserError) as button:
        sessions.follow_link(conversation, 4)  # a button, not a link
    assert button.value.code == "not_a_web_link"
    with pytest.raises(BrowserError) as local:
        sessions.follow_link(conversation, 2)  # a link to loopback
    assert local.value.code.startswith("url_blocked")
    with pytest.raises(BrowserError) as missing:
        sessions.follow_link(conversation, 99)
    assert missing.value.code == "element_not_found"
    with pytest.raises(BrowserError):
        sessions.type_text(conversation, 1, "x")  # a link is not a text field


@sandbox
def test_internal_requests_from_a_page_are_blocked_in_the_browser(
    sessions: BrowserSessions,
) -> None:
    conversation = uuid.uuid4()
    opened = sessions.open(conversation, "https://pages.example.test/")
    session = sessions._sessions[conversation]
    sessions._runner.call(
        lambda: session.page.wait_for_function("document.title.includes('fetched:')", timeout=15000)
    )
    title = sessions.read(conversation)["title"]
    assert (
        "fetched:0" in title and "wsopen" not in title
    )  # every fetch failed, the websocket never opened
    assert session.blocked and set(session.blocked) <= {
        "address_blocked",
        "host_blocked",
        "websocket_blocked",
    }
    assert opened["blocked_requests"] >= 0
    for url in (
        "http://127.0.0.1/",
        "http://10.0.0.1/",
        "http://localhost/",
        "http://host.docker.internal/",
        "http://[::1]/",
        "file:///etc/passwd",
        "http://2130706433/",
    ):
        with pytest.raises(BrowserError) as blocked:
            sessions.open(conversation, url)
        assert (
            blocked.value.code.startswith("url_blocked")
            or blocked.value.code == "url_blocked:scheme_not_allowed"
        )


@sandbox
def test_a_redirect_to_a_private_address_is_blocked(sessions: BrowserSessions) -> None:
    conversation = uuid.uuid4()
    with pytest.raises(BrowserError):  # nothing from the private host is ever loaded
        sessions.open(conversation, "https://pages.example.test/redirect")
    # a page that navigates itself to a private address is stopped by the guard
    with contextlib.suppress(BrowserError):  # the page may be cut off mid-load by the block
        sessions.open(conversation, "https://pages.example.test/js-redirect")
    session = sessions._sessions[conversation]
    for _ in range(50):
        if "address_blocked" in session.blocked:
            break
        time.sleep(0.1)
    assert "address_blocked" in session.blocked
    assert sessions.open(conversation, "https://pages.example.test/")["title"].startswith("Home")


@sandbox
def test_contexts_are_per_conversation_and_reclaimed_after_idle(sessions: BrowserSessions) -> None:
    clock = [0.0]
    manager = BrowserSessions(
        ENDPOINT,
        resolver=lambda host: ["93.184.216.34"],
        configure=configure,
        clock=lambda: clock[0],
        idle_seconds=1800,
    )
    try:
        first, second = uuid.uuid4(), uuid.uuid4()
        manager.open(first, "https://pages.example.test/")
        manager.open(second, "https://pages.example.test/")
        assert manager.active() == 2
        clock[0] = 1000
        manager.read(second)  # activity keeps the second one alive
        clock[0] = 1900
        assert (
            manager.reclaim_now() == 1 and manager.active() == 1
        )  # the first idled for 30+ minutes
        clock[0] = 4000
        assert manager.reclaim_now() == 1 and manager.active() == 0
        assert manager.open(first, "https://pages.example.test/")["title"].startswith(
            "Home"
        )  # reopened fresh
        manager.end(first)
        assert manager.active() == 0
    finally:
        manager.shutdown()


@sandbox
def test_a_sandbox_restart_is_recovered_cleanly(sessions: BrowserSessions) -> None:
    conversation = uuid.uuid4()
    sessions.open(conversation, "https://pages.example.test/")
    sessions._runner.call(lambda: sessions._browser.close())  # the sandbox drops the connection
    with pytest.raises(BrowserError) as lost:
        sessions.read(conversation)
    assert lost.value.code == "browser_session_restarted"
    assert sessions.active() == 0
    assert sessions.open(conversation, "https://pages.example.test/")["title"].startswith("Home")


# -- tool layer (no browser needed) -----------------------------------------------------------
class FakeSessions:
    def __init__(self) -> None:
        self.calls: list[tuple[str, tuple[Any, ...]]] = []
        self.fail: BrowserError | None = None

    def _snapshot(self, action: str) -> dict[str, Any]:
        if self.fail:
            raise self.fail
        return {
            "action": action,
            "url": "https://example.test/p",
            "title": "T",
            "elements": [
                {
                    "ref": i,
                    "tag": "a",
                    "role": "a",
                    "type": "",
                    "name": f"n{i}",
                    "href": "https://example.test/" + str(i),
                }
                for i in range(1, 91)
            ],
            "text": "x" * 5000,
            "blocked_requests": 1,
            "screenshot": b"\x89PNG-fake",
        }

    def open(self, c: Any, url: str) -> dict[str, Any]:
        self.calls.append(("open", (url,)))
        return self._snapshot("open")

    def read(self, c: Any, shot: bool) -> dict[str, Any]:
        self.calls.append(("read", (shot,)))
        return self._snapshot("read")

    def follow_link(self, c: Any, ref: int) -> dict[str, Any]:
        self.calls.append(("follow", (ref,)))
        return self._snapshot("follow")

    def scroll(self, c: Any, direction: str) -> dict[str, Any]:
        self.calls.append(("scroll", (direction,)))
        return self._snapshot("scroll")

    def type_text(self, c: Any, ref: int, text: str) -> dict[str, Any]:
        self.calls.append(("type", (ref, text)))
        return self._snapshot("type")

    def end(self, c: Any) -> None:
        self.calls.append(("end", ()))


def run(tools: BrowserTools, name: str, args: dict[str, Any]) -> dict[str, Any]:
    ids = {k: uuid.uuid4() for k in ("conversation_id", "turn_id", "run_id", "owner_id")}
    return tools.run(name, args, **ids)


def test_results_are_marked_untrusted_bounded_and_the_screenshot_is_kept_for_audit() -> None:
    fake, ledger = FakeSessions(), Ledger()
    tools = BrowserTools(fake, ledger)  # type: ignore[arg-type]
    result = run(tools, "browser_read", {"include_screenshot": True})
    assert result["untrusted_web_content"] is True and result["notice"] == UNTRUSTED_NOTICE
    assert len(result["elements"]) == 60 and result["elements_omitted"] == 30
    assert len(result["text"]) == 3000 and result["text_truncated"] is True
    assert (
        "screenshot" not in result and result["screenshot_stored"] is True
    )  # the image is stored, not sent
    assert ledger.rows[0]["screenshot"] == b"\x89PNG-fake" and ledger.rows[0]["outcome"] == "ok"
    assert ledger.rows[0]["url"] == "https://example.test/p" and ledger.rows[0]["page_title"] == "T"


def test_typed_text_is_never_recorded_only_its_length() -> None:
    fake, ledger = FakeSessions(), Ledger()
    tools = BrowserTools(fake, ledger)  # type: ignore[arg-type]
    run(tools, "browser_type", {"ref": 3, "text": "s3cret-password"})
    assert fake.calls[0] == ("type", (3, "s3cret-password"))
    stored = repr(ledger.rows[0])
    assert "s3cret" not in stored and "15 个字符" in ledger.rows[0]["action"]


def test_failures_are_audited_and_surface_as_stable_codes() -> None:
    fake, ledger = FakeSessions(), Ledger()
    fake.fail = BrowserError("url_blocked:address_blocked")
    tools = BrowserTools(fake, ledger)  # type: ignore[arg-type]
    with pytest.raises(AgentError) as blocked:
        run(tools, "browser_open", {"url": "http://127.0.0.1/"})
    assert (
        str(blocked.value)
        and ledger.rows[0]["outcome"] == "error"
        and ledger.rows[0]["error_code"] == "url_blocked:address_blocked"
    )
    fake.fail = None
    for name, args in (
        ("browser_open", {}),
        ("browser_follow_link", {"ref": "1"}),
        ("browser_follow_link", {"ref": True}),
        ("browser_scroll", {"direction": "down", "x": 1}),
        ("browser_type", {"ref": 1, "text": 5}),
        ("browser_nope", {}),
    ):
        with pytest.raises(AgentError):
            run(tools, name, args)
    assert all(r["outcome"] == "error" for r in ledger.rows)


def test_the_tool_declarations_are_fixed_and_closed() -> None:
    declared = browser_tools()
    assert tuple(t["name"] for t in declared) == BROWSER_TOOL_NAMES
    for tool in declared:
        assert tool["parameters"]["additionalProperties"] is False
    assert "不提交" in declared[4]["description"] and "content" not in str(declared)
