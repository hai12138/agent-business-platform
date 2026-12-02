# ruff: noqa: E501, UP031
"""Sandboxed browser sessions: one fresh Playwright context per conversation.

The Playwright sync API is bound to the thread that started it, so every operation runs on one
dedicated runner thread. A context is created lazily on the first tool call, destroyed when the
conversation ends or after 30 idle minutes, and recreated cleanly if the sandbox restarts.
There are no time or step limits besides idle reclaim."""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable, Iterable
from concurrent.futures import Future
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit
from uuid import UUID

from .guard import Decision, Resolver, check_url, system_resolver

IDLE_SECONDS = 30 * 60
VIEWPORT = {"width": 1280, "height": 800}
MAX_ELEMENTS = 80
MAX_TEXT = 4000
RESTART_MARKERS = ("closed", "disconnected", "connection", "target page", "has been closed")

_COLLECT = """
() => {
  const selector = 'a[href], button, input, select, textarea, [role=button], [role=link], [contenteditable=true]';
  const visible = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  document.querySelectorAll('[data-agent-ref]').forEach(el => el.removeAttribute('data-agent-ref'));
  const out = []; let n = 0;
  for (const el of document.querySelectorAll(selector)) {
    if (!visible(el)) continue; n += 1; el.setAttribute('data-agent-ref', String(n));
    const tag = el.tagName.toLowerCase();
    out.push({ref: n, tag, role: el.getAttribute('role') || tag, type: el.getAttribute('type') || '',
      name: (el.getAttribute('aria-label') || el.innerText || el.getAttribute('placeholder') || el.getAttribute('title') || el.getAttribute('name') || '').trim().slice(0, 120),
      href: tag === 'a' ? el.href : ''});
    if (n >= %d) break;
  }
  return {elements: out, text: (document.body ? document.body.innerText : '').slice(0, %d)};
}
""" % (MAX_ELEMENTS, MAX_TEXT)


class BrowserError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass
class _Session:
    context: Any
    page: Any
    last_used: float
    blocked: list[str] = field(default_factory=list)


class _Runner:
    """Executes callables on one thread, with a periodic idle hook."""

    def __init__(self, tick: Callable[[], object], interval: float = 30.0) -> None:
        self._queue: queue.Queue[tuple[Callable[[], Any], Future[Any]] | None] = queue.Queue()
        self._tick, self._interval = tick, interval
        self._thread = threading.Thread(target=self._loop, daemon=True, name="browser-runner")
        self._thread.start()

    def _loop(self) -> None:
        while True:
            try:
                item = self._queue.get(timeout=self._interval)
            except queue.Empty:
                try:
                    self._tick()
                except Exception:  # noqa: BLE001 - reclaim is retried on the next tick
                    pass
                continue
            if item is None:
                return
            function, future = item
            try:
                future.set_result(function())
            except BaseException as error:  # noqa: BLE001 - delivered to the caller
                future.set_exception(error)

    def call(self, function: Callable[[], Any]) -> Any:
        future: Future[Any] = Future()
        self._queue.put((function, future))
        return future.result()

    def stop(self) -> None:
        self._queue.put(None)


class BrowserSessions:
    def __init__(
        self,
        endpoint: str,
        *,
        own_hosts: Iterable[str] = (),
        resolver: Resolver = system_resolver,
        clock: Callable[[], float] = time.monotonic,
        playwright_factory: Callable[[], Any] | None = None,
        idle_seconds: float = IDLE_SECONDS,
        tick_seconds: float = 1.0,
        configure: Callable[[Any], None] | None = None,
    ) -> None:
        self._endpoint, self._own, self._resolver = endpoint, tuple(own_hosts), resolver
        self._clock, self._idle = clock, idle_seconds
        self._factory = playwright_factory
        self._configure = configure
        self._sessions: dict[UUID, _Session] = {}
        self._playwright: Any = None
        self._browser: Any = None
        self._runner = _Runner(self._maintain, tick_seconds)

    # -- plumbing ----------------------------------------------------------------------------
    def _connect(self) -> Any:
        if self._browser is not None and self._browser.is_connected():
            return self._browser
        if self._playwright is None:
            if self._factory is not None:
                self._playwright = self._factory()
            else:
                from playwright.sync_api import sync_playwright

                self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.connect(self._endpoint)
        return self._browser

    def _drop_all(self) -> None:
        self._sessions.clear()
        self._browser = None

    def _guard(self, url: str) -> Decision:
        return check_url(url, self._resolver, self._own)

    def _new_session(self) -> _Session:
        browser = self._connect()
        context = browser.new_context(
            viewport=VIEWPORT,
            accept_downloads=False,
            service_workers="block",
            java_script_enabled=True,
        )
        session = _Session(context, None, self._clock())

        def guarded(route: Any) -> None:
            if route.request.url == "about:blank":
                route.fallback()
                return
            decision = self._guard(route.request.url)
            if decision.allowed:
                route.fallback()
            else:
                session.blocked.append(decision.reason)
                route.abort("blockedbyclient")

        def guarded_socket(socket: Any) -> None:
            if self._guard(socket.url).allowed:
                socket.connect_to_server()
            else:
                session.blocked.append("websocket_blocked")
                socket.close(code=1008, reason="blocked")

        if self._configure is not None:
            self._configure(context)  # test hook: earlier routes, so the guard runs first
        context.route("**/*", guarded)
        context.route_web_socket("**/*", guarded_socket)
        session.page = context.new_page()
        return session

    def _session(self, conversation: UUID, create: bool = False) -> _Session:
        """The live session; only `open` may start one (lazily, on the first browser call)."""
        session = self._sessions.get(conversation)
        if session is not None and (session.page.is_closed() or not self._browser_alive()):
            self._close(conversation)
            session = None
            if not create:
                raise BrowserError("browser_session_restarted")
        if session is None:
            if not create:
                raise BrowserError("no_page_open")
            session = self._new_session()
            self._sessions[conversation] = session
        session.last_used = self._clock()
        return session

    def _browser_alive(self) -> bool:
        return self._browser is not None and bool(self._browser.is_connected())

    def _close(self, conversation: UUID) -> None:
        session = self._sessions.pop(conversation, None)
        if session is not None:
            try:
                session.context.close()
            except Exception:  # noqa: BLE001 - already gone
                pass

    def _run(
        self,
        conversation: UUID,
        work: Callable[[_Session], dict[str, Any]],
        create: bool = False,
    ) -> dict[str, Any]:
        def job() -> dict[str, Any]:
            try:
                return work(self._session(conversation, create))
            except BrowserError:
                raise
            except Exception as error:  # noqa: BLE001 - classified below
                text = str(error).lower()
                if any(marker in text for marker in RESTART_MARKERS):
                    self._drop_all()
                    raise BrowserError("browser_session_restarted") from error
                raise BrowserError("browser_action_failed") from error

        return self._runner.call(job)  # type: ignore[no-any-return]

    # -- operations --------------------------------------------------------------------------
    def open(self, conversation: UUID, url: str) -> dict[str, Any]:
        decision = self._guard(url)
        if not decision.allowed:
            raise BrowserError("url_blocked:" + decision.reason)

        def work(session: _Session) -> dict[str, Any]:
            self._navigate(session, url)
            return self._snapshot(session, "browser_open")

        return self._run(conversation, work, create=True)

    @staticmethod
    def _navigate(session: _Session, url: str) -> None:
        session.blocked.clear()
        if session.page.url.startswith("chrome-error:"):
            session.page.goto("about:blank")  # leave the error page of a blocked navigation
        session.page.goto(url, wait_until="domcontentloaded", timeout=45000)

    def read(self, conversation: UUID, screenshot: bool = False) -> dict[str, Any]:
        def work(session: _Session) -> dict[str, Any]:
            return self._snapshot(session, "browser_read", screenshot=screenshot)

        return self._run(conversation, work)

    def follow_link(self, conversation: UUID, ref: int) -> dict[str, Any]:
        def work(session: _Session) -> dict[str, Any]:
            element = session.page.locator(f'[data-agent-ref="{int(ref)}"]')
            if element.count() != 1:
                raise BrowserError("element_not_found")
            info = element.evaluate("el => ({tag: el.tagName.toLowerCase(), href: el.href || ''})")
            if info["tag"] != "a" or urlsplit(info["href"]).scheme not in ("http", "https"):
                raise BrowserError("not_a_web_link")
            decision = self._guard(info["href"])
            if not decision.allowed:
                raise BrowserError("url_blocked:" + decision.reason)
            self._navigate(session, info["href"])
            return self._snapshot(session, "browser_follow_link")

        return self._run(conversation, work)

    def scroll(self, conversation: UUID, direction: str) -> dict[str, Any]:
        if direction not in ("down", "up", "top", "bottom"):
            raise BrowserError("scroll_direction_invalid")

        def work(session: _Session) -> dict[str, Any]:
            script = {
                "down": "window.scrollBy(0, window.innerHeight * 0.8)",
                "up": "window.scrollBy(0, -window.innerHeight * 0.8)",
                "top": "window.scrollTo(0, 0)",
                "bottom": "window.scrollTo(0, document.body.scrollHeight)",
            }[direction]
            session.page.evaluate("() => " + script)
            return self._snapshot(session, "browser_scroll")

        return self._run(conversation, work)

    def type_text(self, conversation: UUID, ref: int, text: str) -> dict[str, Any]:
        def work(session: _Session) -> dict[str, Any]:
            element = session.page.locator(f'[data-agent-ref="{int(ref)}"]')
            if element.count() != 1:
                raise BrowserError("element_not_found")
            if not element.evaluate(
                "el => ['input','textarea'].includes(el.tagName.toLowerCase()) || el.isContentEditable"
            ):
                raise BrowserError("not_a_text_field")
            element.fill(text)  # fills only: never Enter, never a submit
            return self._snapshot(session, "browser_type")

        return self._run(conversation, work)

    def _snapshot(
        self, session: _Session, action: str, *, screenshot: bool = True
    ) -> dict[str, Any]:
        page = session.page
        data = page.evaluate(_COLLECT)
        return {
            "action": action,
            "url": page.url,
            "title": page.title(),
            "elements": data["elements"],
            "text": data["text"],
            "blocked_requests": len(session.blocked),
            "screenshot": page.screenshot(type="png") if screenshot else None,
        }

    # -- lifecycle ---------------------------------------------------------------------------
    def end(self, conversation: UUID) -> None:
        self._runner.call(lambda: self._close(conversation))

    def _maintain(self) -> None:
        """Runner idle tick: let pending page events (route handlers) run, then reclaim."""
        for session in list(self._sessions.values()):
            try:
                session.page.wait_for_timeout(20)
            except Exception:  # noqa: BLE001 - a dead page is dropped on its next use
                continue
        self.reclaim_idle()

    def reclaim_idle(self) -> int:
        """Destroy contexts idle for 30 minutes; the runner thread calls this periodically."""
        cutoff = self._clock() - self._idle
        stale = [c for c, s in self._sessions.items() if s.last_used < cutoff]
        for conversation in stale:
            self._close(conversation)
        return len(stale)

    def reclaim_now(self) -> int:
        return int(self._runner.call(self.reclaim_idle))

    def active(self) -> int:
        return len(self._sessions)

    def shutdown(self) -> None:
        def stop() -> None:
            for conversation in list(self._sessions):
                self._close(conversation)
            if self._browser is not None:
                try:
                    self._browser.close()
                except Exception:  # noqa: BLE001
                    pass
            if self._playwright is not None:
                try:
                    self._playwright.stop()
                except Exception:  # noqa: BLE001
                    pass

        self._runner.call(stop)
        self._runner.stop()
