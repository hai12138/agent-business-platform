from __future__ import annotations

import asyncio
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from threading import Event
from typing import cast

import pytest
from anyio import CancelScope, to_thread
from starlette.concurrency import run_in_threadpool
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from agent_platform_api.authorization import http as access_http
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import AuthorizationDecision
from agent_platform_api.authorization.http import AccessMiddleware

_actor: ContextVar[str | None] = ContextVar("synthetic_request_actor", default=None)


async def _request(
    app: ASGIApp, token: str, path: str = "/v1/access/session",
    messages: list[Message] | None = None,
) -> list[Message]:
    messages = [] if messages is None else messages

    async def receive() -> Message:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: Message) -> None:
        messages.append(message)

    scope: Scope = {
        "type": "http", "method": "GET", "path": path, "root_path": "",
        "headers": [(b"authorization", f"Bearer {token}".encode())],
        "query_string": b"",
    }
    await app(scope, receive, send)
    return messages


async def _until(check: Callable[[], bool]) -> None:
    # Bounded event-loop observation; never consume a worker to wait for a worker.
    async with asyncio.timeout(2):
        while not check():
            await asyncio.sleep(0.001)


def test_contended_transaction_entry_leaves_sync_health_and_holder_workers_available() -> None:
    async def scenario() -> None:
        limiter = to_thread.current_default_thread_limiter()
        old_tokens = limiter.total_tokens
        limiter.total_tokens = 2
        release_latch = Event()
        holder_in_app = asyncio.Event()
        continue_holder = asyncio.Event()
        created: list[str] = []
        entered: list[str] = []
        exited: list[str] = []

        class Access:
            def authenticated(self, token: str) -> object:
                created.append(token)
                return self.transaction(token)

            @contextmanager
            def transaction(self, token: str) -> Iterator[None]:
                if token != "holder":
                    # Fixture watchdog makes even the old implementation terminate.
                    if not release_latch.wait(3):
                        raise TimeoutError("synthetic latch watchdog")
                handle = _actor.set(token)
                entered.append(token)
                try:
                    yield
                finally:
                    assert _actor.get() == token
                    exited.append(token)
                    _actor.reset(handle)
                    if token == "holder":
                        release_latch.set()

        async def app(scope: Scope, receive: Receive, send: Send) -> None:
            if scope["path"] == "/health":
                assert await run_in_threadpool(lambda: _actor.get()) is None
            else:
                if _actor.get() == "holder":
                    holder_in_app.set()
                    await continue_holder.wait()
                assert await run_in_threadpool(_actor.get) in created
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        middleware = AccessMiddleware(app, cast(AccessApplication, Access()))
        holder = asyncio.create_task(_request(middleware, "holder"))
        tasks = [holder]
        try:
            await asyncio.wait_for(holder_in_app.wait(), 2)
            tasks.extend(asyncio.create_task(_request(middleware, f"waiter-{i}")) for i in range(2))
            await _until(lambda: len(created) == 3)
            # All requests are scheduled before probing the unrelated sync endpoint.
            health = asyncio.create_task(_request(middleware, "unused", "/health"))
            tasks.append(health)
            done, _ = await asyncio.wait([health], timeout=0.3)
            healthy_while_contended = health in done
            continue_holder.set()
            done, _ = await asyncio.wait([holder], timeout=0.3)
            holder_completed = holder in done
        finally:
            release_latch.set()
            continue_holder.set()
            await asyncio.wait_for(asyncio.gather(*tasks), 5)
            limiter.total_tokens = old_tokens
        assert healthy_while_contended, "transaction waiters exhausted the default worker pool"
        assert holder_completed, "the latch holder could not run its handler/transaction exit"
        assert sorted(entered) == sorted(exited) == sorted(created)
        assert _actor.get() is None

    asyncio.run(scenario())


@pytest.mark.parametrize("phase", ["enter", "admit", "route", "exit"])
@pytest.mark.parametrize("cancellation", ["raw", "structured"])
def test_cancellation_drains_workers_before_one_transaction_exit(
    monkeypatch: pytest.MonkeyPatch, phase: str, cancellation: str,
) -> None:
    async def scenario() -> None:
        gate = Event()
        reached = Event()
        calls: list[str] = []
        errors: list[type[BaseException] | None] = []
        outgoing: list[Message] = []
        scopes: list[CancelScope] = []

        def checkpoint(current: str) -> None:
            assert _actor.get() == "actor"
            calls.append(current + "_start")
            if current == phase:
                reached.set()
                if not gate.wait(3):
                    raise TimeoutError("synthetic worker watchdog")
            calls.append(current + "_end")

        class Access:
            @contextmanager
            def authenticated(self, token: str) -> Iterator[None]:
                handle = _actor.set(token)
                try:
                    checkpoint("enter")
                    try:
                        yield
                    except BaseException as error:
                        errors.append(type(error))
                        raise
                    else:
                        errors.append(None)
                    finally:
                        checkpoint("exit")
                finally:
                    _actor.reset(handle)

        original_admit = access_http._admit

        def admit(
            access: AccessApplication, scope: Scope, body: bytes,
        ) -> tuple[access_http._Route, AuthorizationDecision | None]:
            checkpoint("admit")
            return original_admit(access, scope, body)

        monkeypatch.setattr(access_http, "_admit", admit)

        async def app(scope: Scope, receive: Receive, send: Send) -> None:
            await run_in_threadpool(checkpoint, "route")
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        middleware = AccessMiddleware(app, cast(AccessApplication, Access()))

        async def invoke() -> None:
            if cancellation == "structured":
                with CancelScope() as scope:
                    scopes.append(scope)
                    await _request(middleware, "actor", messages=outgoing)
            else:
                await _request(middleware, "actor", messages=outgoing)

        task = asyncio.create_task(invoke())
        try:
            await _until(reached.is_set)
            if cancellation == "raw":
                task.cancel()
            else:
                scopes[0].cancel()
            for _ in range(10):
                await asyncio.sleep(0)
            assert not task.done()
            assert calls.count("exit_start") == (1 if phase == "exit" else 0)
            if cancellation == "raw":
                task.cancel()  # A second cancellation cannot abandon the cleanup worker.
            gate.set()
            result = await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 4)
            if cancellation == "raw":
                assert isinstance(result[0], asyncio.CancelledError)
            else:
                assert len(result) == 1 and result[0] is None
        finally:
            gate.set()
            await asyncio.wait_for(asyncio.gather(task, return_exceptions=True), 4)
        assert calls.count("exit_start") == calls.count("exit_end") == 1
        assert calls.index(phase + "_end") <= calls.index("exit_end")
        # Once commit itself started, cancellation only waits for its real outcome.
        assert errors == ([None] if phase == "exit" else [asyncio.CancelledError])
        assert outgoing == []
        assert _actor.get() is None

    asyncio.run(scenario())


@pytest.mark.parametrize("failure", ["enter", "route", "commit", "response"])
def test_failure_never_sends_buffered_success_or_double_exits(failure: str) -> None:
    events: list[str] = []

    class Access:
        @contextmanager
        def authenticated(self, token: str) -> Iterator[None]:
            if failure == "enter":
                raise RuntimeError("synthetic authentication failure")
            handle = _actor.set(token)
            events.append("enter")
            try:
                yield
            except BaseException:
                events.append("rollback")
                raise
            else:
                events.append("commit")
                if failure == "commit":
                    raise RuntimeError("synthetic deferred commit failure")
            finally:
                _actor.reset(handle)
                events.append("exit")

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        assert await run_in_threadpool(_actor.get) == "actor"
        if failure == "route":
            raise RuntimeError("synthetic route failure")
        await send({
            "type": "http.response.start", "status": 400 if failure == "response" else 200,
            "headers": [],
        })
        await send({"type": "http.response.body", "body": b"bounded failure"})

    middleware = AccessMiddleware(app, cast(AccessApplication, Access()))
    messages = asyncio.run(_request(middleware, "actor"))
    status = next(
        message["status"] for message in messages if message["type"] == "http.response.start"
    )
    assert status == (400 if failure == "response" else 503)
    assert events == {
        "enter": [], "route": ["enter", "rollback", "exit"],
        "commit": ["enter", "commit", "exit"], "response": ["enter", "rollback", "exit"],
    }[failure]
    assert _actor.get() is None


def test_same_middleware_is_reusable_across_event_loops_with_isolated_contexts() -> None:
    observed: list[str] = []

    class Access:
        @contextmanager
        def authenticated(self, token: str) -> Iterator[None]:
            handle = _actor.set(token)
            try:
                yield
            finally:
                assert _actor.get() == token
                _actor.reset(handle)

    async def app(scope: Scope, receive: Receive, send: Send) -> None:
        before = _actor.get()
        assert before is not None
        await asyncio.sleep(0)
        assert await run_in_threadpool(_actor.get) == before
        observed.append(before)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    middleware = AccessMiddleware(app, cast(AccessApplication, Access()))

    async def scenario() -> None:
        await asyncio.gather(*(_request(middleware, f"actor-{i}") for i in range(5)))
        assert _actor.get() is None

    asyncio.run(scenario())
    asyncio.run(scenario())
    assert sorted(observed) == sorted([f"actor-{i}" for i in range(5)] * 2)


@pytest.mark.parametrize("cancellation", ["raw", "structured"])
def test_cancel_while_queued_for_entry_never_leaks_the_late_acquired_transaction(
    cancellation: str,
) -> None:
    async def scenario() -> None:
        gate, entered = Event(), Event()
        active = 0
        maximum = 0
        exited: list[tuple[str, type[BaseException] | None]] = []
        scopes: list[CancelScope] = []
        outgoing: list[Message] = []

        class Access:
            @contextmanager
            def authenticated(self, token: str) -> Iterator[None]:
                nonlocal active, maximum
                active += 1
                maximum = max(maximum, active)
                try:
                    if token == "first":
                        entered.set()
                        if not gate.wait(3):
                            raise TimeoutError("synthetic entry watchdog")
                finally:
                    active -= 1
                handle = _actor.set(token)
                try:
                    yield
                except BaseException as error:
                    exited.append((token, type(error)))
                    raise
                else:
                    exited.append((token, None))
                finally:
                    _actor.reset(handle)

        async def app(scope: Scope, receive: Receive, send: Send) -> None:
            assert await run_in_threadpool(_actor.get) == "first"
            await send({"type": "http.response.start", "status": 200, "headers": []})
            await send({"type": "http.response.body", "body": b"ok"})

        middleware = AccessMiddleware(app, cast(AccessApplication, Access()))
        first = asyncio.create_task(_request(middleware, "first"))

        async def second_request() -> None:
            if cancellation == "structured":
                with CancelScope() as scope:
                    scopes.append(scope)
                    await _request(middleware, "second", messages=outgoing)
            else:
                await _request(middleware, "second", messages=outgoing)

        second: asyncio.Task[None] | None = None
        try:
            await _until(entered.is_set)
            second = asyncio.create_task(second_request())
            await _until(lambda: access_http._entry_limiter().statistics().tasks_waiting == 1)
            if cancellation == "raw":
                second.cancel()
            else:
                scopes[0].cancel()
            await asyncio.sleep(0)
            gate.set()
            results = await asyncio.wait_for(
                asyncio.gather(first, second, return_exceptions=True), 4,
            )
            assert isinstance(results[0], list)
            assert (isinstance(results[1], asyncio.CancelledError)
                    if cancellation == "raw" else results[1] is None)
        finally:
            gate.set()
            await asyncio.wait_for(asyncio.gather(
                first, *([] if second is None else [second]), return_exceptions=True,
            ), 4)
        assert maximum == 1
        assert sorted(exited, key=lambda row: row[0]) == [
            ("first", None), ("second", asyncio.CancelledError),
        ]
        assert outgoing == []
        assert _actor.get() is None

    asyncio.run(scenario())


def test_internal_task_cancellation_is_consumed_without_drain_loop() -> None:
    async def scenario() -> None:
        async def cancelled() -> None:
            raise asyncio.CancelledError()

        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(access_http._complete(asyncio.create_task(cancelled())), 1)

    asyncio.run(scenario())
