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
from .site_match import host_matches_site

IDLE_SECONDS = 30 * 60
VIEWPORT = {"width": 1280, "height": 800}
MAX_ELEMENTS = 120
MAX_TEXT = 4000
RESTART_MARKERS = ("closed", "disconnected", "connection", "target page", "has been closed")

_COLLECT = """
({offset, cap, textCap}) => {
  const selector = 'a[href], button, input, select, textarea, [role=button], [role=link], [contenteditable=true]';
  const visible = el => { const r = el.getBoundingClientRect(); const s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none'; };
  document.querySelectorAll('[data-agent-ref]').forEach(el => el.removeAttribute('data-agent-ref'));
  const out = []; let n = offset;
  for (const el of document.querySelectorAll(selector)) {
    if (n >= cap) break;
    if (!visible(el)) continue; n += 1; el.setAttribute('data-agent-ref', String(n));
    const tag = el.tagName.toLowerCase();
    out.push({ref: n, tag, role: el.getAttribute('role') || tag, type: el.getAttribute('type') || '',
      name: (el.getAttribute('aria-label') || el.innerText || el.getAttribute('placeholder') || el.getAttribute('title') || el.getAttribute('name') || '').trim().slice(0, 120),
      href: tag === 'a' ? el.href : ''});
  }
  return {elements: out, text: (document.body ? document.body.innerText : '').slice(0, textCap)};
}
"""


_DESCRIBE = """
el => {
  const tag = el.tagName.toLowerCase();
  const form = el.form || el.closest('form');
  const fields = [];
  if (form) {
    for (const f of form.elements) {
      if (!f.name || ['submit','button','reset','image'].includes(f.type)) continue;
      const kind = f.type || f.tagName.toLowerCase();
      const entry = {name: f.name, type: kind};
      if (kind === 'password') entry.state = f.value ? 'filled' : 'empty';
      else if (kind === 'file') entry.state = f.files && f.files.length ? 'filled' : 'empty';
      else if (kind === 'checkbox' || kind === 'radio') entry.value = f.checked ? 'checked' : 'unchecked';
      else entry.value = String(f.value || '').slice(0, 200);
      fields.push(entry);
    }
  }
  const identity = {tag, type: el.getAttribute('type') || '', name: el.getAttribute('name') || '',
    id: el.id || '', text: (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().slice(0, 120),
    href: tag === 'a' ? el.href : '', form_action: form ? form.action : '', form_method: form ? (form.method || 'get') : ''};
  const label = (identity.text || identity.name || identity.id || tag);
  const hints = [el.getAttribute('placeholder'), el.getAttribute('aria-label'), el.getAttribute('title'),
    ...Array.from(el.labels || []).map(l => l.innerText)];
  let node = el;
  for (let i = 0; i < 3 && node; i++, node = node.parentElement) {
    const before = node.previousElementSibling;
    const note = before ? (before.innerText || '').trim() : '';
    if (note && note.length <= 30) hints.push(note);
  }
  return {identity, label: tag + ' "' + label + '"', fields, hints: hints.filter(Boolean).join(' ').slice(0, 300),
          fingerprint: {identity, fields}};
}
"""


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
    refs: dict[int, Any] = field(default_factory=dict)
    secrets: set[str] = field(default_factory=set)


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
        on_close: Callable[[UUID], object] | None = None,
    ) -> None:
        self._on_close = on_close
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
        if session is not None and self._on_close is not None:
            try:
                self._on_close(conversation)  # pending actions of a vanished page are invalid
            except Exception:  # noqa: BLE001 - invalidation is retried by the action worker
                pass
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
            element, _frame = self._locate(session, ref)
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
            element, _frame = self._locate(session, ref)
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
        try:
            page.wait_for_load_state("networkidle", timeout=3000)
        except Exception:  # noqa: BLE001 - a busy page is read as it is
            pass
        elements, text, refs = self._collect(page)
        session.refs = refs
        return {
            "action": action,
            "url": page.url,
            "title": page.title(),
            "elements": elements,
            "text": text,
            "blocked_requests": len(session.blocked),
            "screenshot": page.screenshot(type="png") if screenshot else None,
        }

    @staticmethod
    def _collect(page: Any) -> tuple[list[dict[str, Any]], str, dict[int, Any]]:
        """Interactive elements of the page and of its frames (login forms are often framed):
        one numbering across frames, each element tagged with its frame's host."""
        elements: list[dict[str, Any]] = []
        refs: dict[int, Any] = {}
        texts: list[str] = []
        budget = MAX_TEXT
        main = page.main_frame
        for frame in [main, *[f for f in page.frames if f != main]]:
            if len(elements) >= MAX_ELEMENTS or budget <= 0:
                break
            if frame != main and urlsplit(frame.url).scheme not in ("http", "https"):
                continue
            try:
                data = frame.evaluate(
                    _COLLECT, {"offset": len(elements), "cap": MAX_ELEMENTS, "textCap": budget}
                )
            except Exception:  # noqa: BLE001 - a frame that navigated away is skipped
                continue
            host = "" if frame == main else (urlsplit(frame.url).hostname or "")
            for item in data["elements"]:
                if host:
                    item["frame"] = host
                refs[item["ref"]] = frame
                elements.append(item)
            part = str(data["text"]).strip()
            if part:
                texts.append(part if frame == main else f"[内嵌页面 {host}]\n{part}")
                budget -= len(part)
        return elements, "\n".join(texts)[:MAX_TEXT], refs

    @staticmethod
    def _locate(session: _Session, ref: int) -> tuple[Any, Any]:
        """The one element carrying this ref and the frame it lives in."""
        frame = session.refs.get(int(ref))
        if frame is None:
            raise BrowserError("element_not_found")
        element = frame.locator(f'[data-agent-ref="{int(ref)}"]')
        if element.count() != 1:
            raise BrowserError("element_not_found")
        return element, frame

    # -- D2: login, described targets, confirmed actions, secure input ----------------------------
    def has_session(self, conversation: UUID) -> bool:
        return bool(self._runner.call(lambda: conversation in self._sessions))

    def describe(self, conversation: UUID, ref: int) -> dict[str, Any]:
        """Identity of the target element, the form it would submit and a screenshot."""

        def work(session: _Session) -> dict[str, Any]:
            return {
                **self._describe(session, ref),
                "screenshot": session.page.screenshot(type="png"),
            }

        return self._run(conversation, work)

    @staticmethod
    def _describe(session: _Session, ref: int) -> dict[str, Any]:
        element, frame = BrowserSessions._locate(session, ref)
        info = element.evaluate(_DESCRIBE)
        # values the platform filled from a site account are never recorded or shown as text
        for entry in info["fields"]:
            if entry.get("value") in session.secrets:
                entry.pop("value")
                entry["state"] = "filled"
        info["fingerprint"]["fields"] = info["fields"]
        framed = frame != session.page.main_frame
        info["identity"]["frame_url"] = frame.url if framed else ""
        info["fingerprint"]["identity"] = info["identity"]
        return {"url": session.page.url, **info}

    def login(
        self,
        conversation: UUID,
        username_ref: int,
        password_ref: int,
        site: str,
        username: str,
        password: str,
    ) -> dict[str, Any]:
        """Fill the saved account into the page: only on its site, only a password-type field."""

        def work(session: _Session) -> dict[str, Any]:
            page_url = urlsplit(session.page.url)
            if page_url.scheme != "https":
                raise BrowserError("login_requires_https")
            host = page_url.hostname or ""
            if not host_matches_site(host, site):
                raise BrowserError("login_site_mismatch")
            if int(username_ref) == int(password_ref):
                raise BrowserError("login_fields_invalid")
            user_box, user_frame = self._locate(session, username_ref)
            pass_box, pass_frame = self._locate(session, password_ref)
            for frame in (user_frame, pass_frame):  # a framed form must be https on the same site
                if frame != session.page.main_frame:
                    framed = urlsplit(frame.url)
                    if framed.scheme != "https":
                        raise BrowserError("login_requires_https")
                    if not host_matches_site(framed.hostname or "", site):
                        raise BrowserError("login_site_mismatch")
            if (
                pass_box.evaluate(
                    "el => el.tagName.toLowerCase() === 'input' && el.type === 'password'"
                )
                is not True
            ):
                raise BrowserError("not_a_password_field")
            if (
                user_box.evaluate(
                    "el => el.tagName.toLowerCase() === 'input' && !['password','file','checkbox','radio','button','submit','hidden'].includes(el.type)"
                )
                is not True
            ):
                raise BrowserError("not_a_text_field")
            user_box.fill(username)
            pass_box.fill(password)
            session.secrets.update({username, password})  # fills only: no Enter, no submit
            return self._snapshot(session, "browser_login")

        return self._run(conversation, work)

    def act(
        self,
        conversation: UUID,
        ref: int,
        action: str,
        expected: dict[str, Any],
        value: str | None = None,
        file: tuple[str, str, bytes] | None = None,
    ) -> dict[str, Any]:
        """Run a confirmed action once the page and target are verified unchanged."""

        def work(session: _Session) -> dict[str, Any]:
            current = self._describe(session, ref)
            if current.get("fingerprint") != expected:
                raise BrowserError("page_changed")
            element, _frame = self._locate(session, ref)
            session.blocked.clear()
            if action == "click":
                element.click(timeout=15000)
            elif action == "press_enter":
                element.press("Enter", timeout=15000)
            elif action == "submit":
                if (
                    element.evaluate(
                        "el => { const f = el.form || el.closest('form'); if (!f) return false; f.requestSubmit(); return true }"
                    )
                    is not True
                ):
                    raise BrowserError("no_form_to_submit")
            elif action == "select":
                if value is None:
                    raise BrowserError("select_value_missing")
                element.select_option(value, timeout=15000)
            elif action == "upload":
                if file is None:
                    raise BrowserError("upload_file_missing")
                element.set_input_files(
                    {"name": file[0], "mimeType": file[1], "buffer": file[2]}, timeout=15000
                )
            else:
                raise BrowserError("action_unknown")
            return self._settled_snapshot(session, "browser_act")

        return self._run(conversation, work)

    def _settled_snapshot(self, session: _Session, action: str) -> dict[str, Any]:
        """A snapshot after an action that may have navigated: wait, retry on a replaced page,
        and fall back to the bare page state; the action itself already happened."""
        for _ in range(3):
            try:
                session.page.wait_for_load_state("domcontentloaded", timeout=10000)
            except Exception:  # noqa: BLE001 - nothing navigated
                pass
            try:
                return self._snapshot(session, action)
            except Exception:  # noqa: BLE001 - the context was replaced by a navigation
                session.page.wait_for_timeout(200)
        try:
            shot = session.page.screenshot(type="png")
        except Exception:  # noqa: BLE001
            shot = None
        return {
            "action": action,
            "url": session.page.url,
            "title": "",
            "elements": [],
            "text": "",
            "blocked_requests": len(session.blocked),
            "screenshot": shot,
        }

    def fill_secret(
        self, conversation: UUID, ref: int, expected: dict[str, Any], text: str
    ) -> None:
        """Type the user's secure input into the target (fill only); no snapshot is taken."""

        def work(session: _Session) -> dict[str, Any]:
            current = self._describe(session, ref)
            if current.get("fingerprint") != expected:
                raise BrowserError("page_changed")
            element, _frame = self._locate(session, ref)
            if (
                element.evaluate(
                    "el => ['input','textarea'].includes(el.tagName.toLowerCase()) && !['file','checkbox','radio','button','submit'].includes(el.type)"
                )
                is not True
            ):
                raise BrowserError("not_a_text_field")
            element.fill(text)
            return {}

        self._run(conversation, work)

    # -- D3: human takeover (live frame and the user's input) -------------------------------------
    def capture_frame(self, conversation: UUID) -> tuple[bytes, int, int]:
        """The live view of the context for a takeover: JPEG of the fixed viewport."""

        def work(session: _Session) -> dict[str, Any]:
            return {"image": session.page.screenshot(type="jpeg", quality=60)}

        found = self._run(conversation, work)
        return found["image"], VIEWPORT["width"], VIEWPORT["height"]

    def apply_input(self, conversation: UUID, kind: str, payload: Any) -> None:
        """Replay one validated user input in the page. The network guard stays in force: a
        navigation the user's click starts goes through the same routes as any other."""

        def work(session: _Session) -> dict[str, Any]:
            page = session.page
            if kind == "click":
                page.mouse.click(payload["x"], payload["y"])
            elif kind == "wheel":
                page.mouse.move(payload["x"], payload["y"])
                page.mouse.wheel(payload["dx"], payload["dy"])
            elif kind == "key":
                page.keyboard.press(payload["key"])
            elif kind == "text":
                page.keyboard.type(str(payload), delay=15)
            elif kind == "drag":
                points = payload["points"]
                first = points[0]
                page.mouse.move(first["x"], first["y"])
                page.mouse.down()
                started = time.monotonic()
                for point in points[1:]:
                    wait = point["t"] / 1000 - (time.monotonic() - started)
                    if wait > 0:
                        page.wait_for_timeout(wait * 1000)  # replay at the user's own speed
                    page.mouse.move(point["x"], point["y"])
                page.mouse.up()
            else:
                raise BrowserError("takeover_input_invalid")
            return {}

        self._run(conversation, work)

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
