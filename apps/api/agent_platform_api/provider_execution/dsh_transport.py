"""Explicit DSH composition: network-denied DSH, existing pinned HTTPS in the host.

DSH constructs/parses the provider wire. The host alone sees a real Key, resolves the
approved destination and owns TLS, time/cost bounds and a single HTTP attempt. Nothing
in this module reads an environment credential or activates a running application.
"""

import base64
import hashlib
import json
import os
import re
import stat
import threading
import time
from collections.abc import Callable
from contextvars import copy_context
from dataclasses import dataclass
from datetime import UTC, datetime
from http.client import HTTPResponse
from pathlib import Path
from typing import Literal, cast
from urllib.parse import urlsplit

from pydantic import JsonValue, SecretStr

from agent_platform_api.persistence.connection import (
    platform_database_deadline,
    require_standalone_dispatch,
)
from agent_platform_api.provider_boundary import (
    ANALYST_EXECUTION_PROFILE,
    ProviderBoundaryError,
    chat_operation_endpoint,
    chat_options,
)
from agent_platform_api.provider_http import ProviderUsageResult

from .deadline import NetworkDeadline
from .destination import PinnedHTTPConnection, PinnedHTTPSConnection, resolve_destination
from .domain import (
    PRE_SEND_FAILURE_CODE,
    PRE_SEND_FAILURE_CODES,
    SANDBOX_UNAVAILABLE_CODE,
    ExecutionError,
    ProviderAdmission,
    ProviderClaim,
)
from .dsh_offline import _DshExecutionTransport, dsh_model_sandbox_available
from .observer import ProviderStage, observe
from .snapshot import _unique

_WIRE_LIMIT = 262144
_CALLBACK_SLOT = threading.BoundedSemaphore(1)
_ANALYST_WIRE_LIMIT = 16 * 1024 * 1024
_STREAM_CHUNK = 32768
_ANALYST_REQUEST_LIMIT = 524288
_CURRENT_INTERVAL = 1.0


class _SseTerminal:
    """Recognize only a dispatched [DONE] event, never a successful model result.

    Matches the pinned DSH TextDecoderStream/eventsource-parser 3.1.0 framing:
    exact data value, one optional ASCII space, LF/CR/CRLF, and no EOF flush of
    a pending line or trailing CR. The host's total wire limit bounds this state.
    Original bytes still go to DSH for finish, usage and content validation.
    """

    def __init__(self) -> None:
        self.line = bytearray()
        self.pending_cr = False
        self.first_line = True
        self.data_lines = 0
        self.data_is_done = False

    def _line_ended(self) -> bool:
        line = bytes(self.line)
        self.line.clear()
        if self.first_line:
            self.first_line = False
            # TextDecoder strips an initial UTF-8 BOM; the pinned SSE parser
            # additionally strips its literal three-character BOM spelling.
            line = line.removeprefix(b"\xef\xbb\xbf").removeprefix(b"\xc3\xaf\xc2\xbb\xc2\xbf")
        if not line:
            terminal = self.data_lines == 1 and self.data_is_done
            self.data_lines = 0
            self.data_is_done = False
            return terminal
        if line == b"data" or line.startswith(b"data:"):
            value = line[5:]
            if value.startswith(b" "):
                value = value[1:]
            self.data_lines += 1
            self.data_is_done = self.data_lines == 1 and value == b"[DONE]"
        return False

    def feed(self, chunk: bytes) -> bool:
        for byte in chunk:
            if self.pending_cr:
                self.pending_cr = False
                if self._line_ended():
                    return True
                if byte == 10:
                    continue
            if byte == 13:
                self.pending_cr = True
            elif byte == 10:
                if self._line_ended():
                    return True
            else:
                self.line.append(byte)
        return False


def _bounded_callback[Value](operation: Callable[[], Value], end: float) -> Value:
    """One retained callback at most; expiry cannot produce a late network dispatch."""
    if time.monotonic() >= end or not _CALLBACK_SLOT.acquire(blocking=False):
        raise ProviderBoundaryError("provider_timeout")
    context = copy_context()
    done, abandoned = threading.Event(), threading.Event()
    values: list[Value] = []
    failures: list[BaseException] = []

    def run() -> None:
        try:
            with platform_database_deadline(end):
                value = operation()
            if not abandoned.is_set() and time.monotonic() < end:
                values.append(value)
        except BaseException as error:
            if not abandoned.is_set():
                failures.append(error)
        finally:
            _CALLBACK_SLOT.release()
            done.set()

    thread = threading.Thread(target=lambda: context.run(run), daemon=True, name="dsh-current")
    try:
        thread.start()
    except BaseException:
        _CALLBACK_SLOT.release()
        raise
    if not done.wait(max(0, end - time.monotonic())) or time.monotonic() >= end:
        abandoned.set()
        values.clear()
        raise ProviderBoundaryError("provider_timeout")
    if failures:
        raise failures[0]
    if not values:
        raise ProviderBoundaryError("provider_timeout")
    return values[0]


@dataclass(frozen=True)
class DshArtifactConfiguration:
    node: Path
    runner: Path
    bundle: Path
    bundle_sha256: str
    python: Path
    index_root: Path

    def __post_init__(self) -> None:
        paths = (self.node, self.runner, self.bundle, self.python, self.index_root)
        if (
            not all(isinstance(p, Path) and p.is_absolute() and ".." not in p.parts for p in paths)
            or not re.fullmatch(r"[a-f0-9]{64}", self.bundle_sha256)
            or self.runner.name != "host-runner.mjs"
        ):
            raise ValueError("dsh_artifact_configuration")

    @classmethod
    def from_manifest(cls, path: Path) -> "DshArtifactConfiguration":
        """Read an explicit owner-private non-secret manifest without symlink traversal."""
        if not path.is_absolute() or ".." in path.parts:
            raise ValueError("dsh_artifact_manifest")
        directory = os.open("/", os.O_RDONLY | os.O_DIRECTORY)
        descriptor: int | None = None
        try:
            for part in path.parent.parts[1:]:
                child = os.open(
                    part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=directory
                )
                os.close(directory)
                directory = child
            parent = os.fstat(directory)
            if parent.st_uid != os.getuid() or stat.S_IMODE(parent.st_mode) != 0o700:
                raise ValueError("dsh_artifact_manifest")
            descriptor = os.open(
                path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory
            )
            before = os.fstat(descriptor)
            if (
                not stat.S_ISREG(before.st_mode)
                or before.st_uid != os.getuid()
                or stat.S_IMODE(before.st_mode) != 0o600
                or before.st_nlink != 1
                or before.st_size > 16384
            ):
                raise ValueError("dsh_artifact_manifest")
            data = os.read(descriptor, 16385)
            after = os.fstat(descriptor)
            fields = ("st_dev", "st_ino", "st_size", "st_mtime_ns", "st_ctime_ns", "st_mode")
            if len(data) != before.st_size or any(
                getattr(before, f) != getattr(after, f) for f in fields
            ):
                raise ValueError("dsh_artifact_manifest")
            values = json.loads(data, object_pairs_hook=_unique)
            if (
                not isinstance(values, dict)
                or set(values)
                != {"node", "runner", "bundle", "bundle_sha256", "python", "index_root"}
                or not all(isinstance(value, str) for value in values.values())
            ):
                raise ValueError("dsh_artifact_manifest")
            result = cls(
                node=Path(values["node"]),
                runner=Path(values["runner"]),
                bundle=Path(values["bundle"]),
                bundle_sha256=values["bundle_sha256"],
                python=Path(values["python"]),
                index_root=Path(values["index_root"]),
            )
            if hashlib.sha256(result.bundle.read_bytes()).hexdigest() != result.bundle_sha256:
                raise ValueError("dsh_artifact_pin")
            return result
        except (OSError, TypeError, ValueError):
            raise ValueError("dsh_artifact_manifest") from None
        finally:
            if descriptor is not None:
                os.close(descriptor)
            os.close(directory)


class DshExecutionTransport(_DshExecutionTransport):
    evidence_kind: Literal["real_provider", "synthetic_transport"] = "real_provider"
    contract = "platform-dsh-model/1"
    child_receives_secret = False

    def __init__(self, artifact: DshArtifactConfiguration) -> None:
        super().__init__(
            node=artifact.node,
            runner=artifact.runner,
            bundle=artifact.bundle,
            bundle_sha256=artifact.bundle_sha256,
            python=artifact.python,
            index_root=artifact.index_root,
            fixture={},
            allowed_credential="synthetic-unused-host-owned",
        )

    def _start_frame(self, request: dict[str, JsonValue]) -> dict[str, JsonValue]:
        return {"type": "start", "request": request}

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        direct = admission.configuration.protocol in (
            "dashscope-compatible/1",
            "openai-compatible/1",
        )
        if not direct and not dsh_model_sandbox_available():
            if admission.configuration.execution_profile == ANALYST_EXECUTION_PROFILE:
                # Reasoning-max streaming needs the DSH child; never silently downgrade it.
                raise ProviderBoundaryError(SANDBOX_UNAVAILABLE_CODE)
            direct = True
        if direct:
            from .transport import AdmittedHTTPStransport

            return AdmittedHTTPStransport().run(admission, context, resolve, cancelled)
        require_standalone_dispatch()
        end = time.monotonic() + admission.configuration.timeout_seconds
        callback_lock = threading.Lock()

        def checked[Value](operation: Callable[[], Value]) -> Value:
            # The stream monitor and a dispatch/final check can overlap. Serialize
            # this execution's callbacks, without weakening the global hung-worker cap.
            if not callback_lock.acquire(timeout=max(0.0, end - time.monotonic())):
                raise ProviderBoundaryError("provider_timeout")
            try:
                return _bounded_callback(operation, end)
            finally:
                callback_lock.release()

        return super().run_claim(
            claim,
            admission,
            context,
            lambda: checked(resolve),
            lambda: checked(cancelled),
        )

    def _child_credential(self, resolve: Callable[[], SecretStr]) -> JsonValue:
        # The child uses its own constant placeholder. Real resolution follows TLS.
        return True

    def _http_handler(
        self,
        admission: ProviderAdmission,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
        deadline: float,
    ) -> Callable[[JsonValue], JsonValue]:
        consumed = False

        def exchange(payload: JsonValue) -> JsonValue:
            nonlocal consumed
            if consumed:
                raise ProviderBoundaryError("provider_duplicate_dispatch", outcome_unknown=True)
            consumed = True
            try:
                return _https_exchange(admission, payload, resolve, cancelled, deadline)
            except ProviderBoundaryError as error:
                if not error.outcome_unknown:
                    self.pre_send_code = error.code
                raise

        return exchange

    def _stream_handler(
        self,
        admission: ProviderAdmission,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
        deadline: float,
    ) -> Callable[[str, JsonValue], JsonValue]:
        return _HostStream(admission, resolve, cancelled, deadline).operation


def _wire_body(
    admission: ProviderAdmission,
    payload: JsonValue,
    *,
    analyst_max: bool = False,
) -> str:
    config, options = admission.configuration, admission.configuration.deepseek
    if (
        options is None
        or not isinstance(payload, dict)
        or set(payload) != {"url", "method", "body"}
        or payload["url"] != "https://api.deepseek.com/chat/completions"
        or payload["url"] != config.endpoint
        or payload["method"] != "POST"
        or not isinstance(payload["body"], str)
        or len(payload["body"].encode()) > (_ANALYST_REQUEST_LIMIT if analyst_max else _WIRE_LIMIT)
    ):
        raise ProviderBoundaryError("provider_configuration_invalid")
    body = payload["body"]
    try:
        wire = json.loads(body, object_pairs_hook=_unique)
        if (
            not isinstance(wire, dict)
            or set(wire)
            - {
                "model",
                "messages",
                "stream",
                "stream_options",
                "thinking",
                "max_tokens",
                "response_format",
                "reasoning_effort",
            }
            or wire.get("model") != admission.model_name
            or wire.get("model") != options.model
            or wire.get("stream") is not True
            or wire.get("stream_options") != {"include_usage": True}
            or wire.get("thinking") != {"type": "enabled" if analyst_max else "disabled"}
            or wire.get("reasoning_effort") != ("max" if analyst_max else None)
            or (
                wire.get("max_tokens") != options.max_tokens
                if options.max_tokens is not None
                else wire.get("max_tokens") is not None
                and (type(wire["max_tokens"]) is not int or not 1 <= wire["max_tokens"] <= 393216)
            )
            or wire.get("response_format")
            != ({"type": "json_object"} if admission.business_id is not None else None)
            or not isinstance(wire.get("messages"), list)
            or not 1 <= len(wire["messages"]) <= 2
            or any(
                not isinstance(message, dict)
                or set(message) != {"role", "content"}
                or message["role"] not in {"user", "system"}
                or not isinstance(message["content"], str)
                for message in wire["messages"]
            )
        ):
            raise ValueError
    except (ValueError, TypeError):
        raise ProviderBoundaryError("provider_configuration_invalid") from None
    return body


def _https_exchange(
    admission: ProviderAdmission,
    payload: JsonValue,
    resolve: Callable[[], SecretStr],
    cancelled: Callable[[], bool],
    end: float,
    *,
    validate: Callable[[ProviderAdmission, JsonValue], str] | None = None,
    wire_limit: int = _WIRE_LIMIT,
    on_chunk: Callable[[bytes], None] | None = None,
) -> JsonValue:
    require_standalone_dispatch()
    body = validate(admission, payload) if validate is not None else _wire_body(admission, payload)
    options = (
        chat_options(admission.configuration)
        if validate is not None
        else admission.configuration.deepseek
    )
    assert options is not None
    configuration = admission.configuration
    destination = urlsplit(chat_operation_endpoint(configuration.endpoint, configuration.protocol))
    plain_http = destination.scheme == "http" and configuration.protocol == "openai-compatible/1"
    request_path = (
        destination.path if configuration.protocol == "openai-compatible/1" else "/chat/completions"
    ) or "/chat/completions"

    def local_current() -> None:
        if options.price_valid_until <= datetime.now(UTC):
            raise ProviderBoundaryError("provider_price_unavailable")
        if time.monotonic() >= end:
            raise TimeoutError

    def current() -> None:
        if cancelled():
            raise ProviderBoundaryError("provider_cancelled")
        local_current()

    connection: PinnedHTTPSConnection | PinnedHTTPConnection | None = None
    attempted = False
    connected = False
    deadline = NetworkDeadline(max(0.001, end - time.monotonic()))
    try:
        current()
        deadline.limit(
            min(
                end,
                time.monotonic() + (options.price_valid_until - datetime.now(UTC)).total_seconds(),
            )
        )
        host, port, address = resolve_destination(admission, deadline)
        current()
        connection = (
            PinnedHTTPConnection(host, port, address, deadline)
            if plain_http
            else PinnedHTTPSConnection(host, port, address, deadline)
        )
        connection.connect()
        connected = True
        observe(ProviderStage.TLS_CONNECTED)
        current()
        secret = resolve().get_secret_value()
        if not secret or len(secret) > 8192 or any(not 33 <= ord(c) <= 126 for c in secret):
            raise ProviderBoundaryError("provider_credential_unavailable")
        current()
        deadline.remaining()
        attempted = True
        observe(ProviderStage.REQUEST_ENTERED)
        connection.request(
            "POST",
            request_path,
            body=body.encode(),
            headers={
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
                "Authorization": "Bearer " + secret,
            },
        )
        del secret
        response = connection.getresponse()
        observe(ProviderStage.HTTP_STATUS_RECEIVED, http_status=response.status)
        if 400 <= response.status <= 599:
            # A proven HTTP refusal is independent of an error page's MIME/body.
            # DSH classifies the actual status; no upstream error text crosses IPC.
            return {
                "status": response.status,
                "content_type": "application/json",
                "body_base64": base64.b64encode(
                    b'{"error":{"message":"HTTP request rejected"}}'
                ).decode("ascii"),
            }
        content_type = response.getheader("Content-Type", "").split(";")[0].strip().lower()
        if (
            response.status != 200
            or content_type not in {"text/event-stream", "application/json"}
            or (response.status == 200 and content_type != "text/event-stream")
        ):
            raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
        parts = bytearray()
        terminal = _SseTerminal()
        current()
        while True:
            # The preceding read's current() already checked authority; only
            # bounded in-memory framing has happened since it. Keep local
            # expiry checks here, and check authority after every read below.
            local_current()
            deadline.remaining()
            chunk = response.read1(min(65536, wire_limit + 1 - len(parts)))
            done = False
            if chunk:
                if not parts:
                    observe(ProviderStage.RESPONSE_BODY_STARTED)
                parts.extend(chunk)
                if on_chunk is not None:
                    try:
                        on_chunk(chunk)
                    except Exception:  # noqa: BLE001 -- the tap never changes the exchange
                        on_chunk = None
                if len(parts) <= wire_limit:
                    done = terminal.feed(chunk)
                    if done:
                        observe(ProviderStage.SSE_TERMINAL_RECEIVED)
            else:
                observe(ProviderStage.RESPONSE_EOF_RECEIVED)
            # Observations above record received framing only. Even DONE/EOF
            # cannot return bytes to DSH until current authority is checked.
            current()
            deadline.remaining()
            if len(parts) > wire_limit:
                raise ProviderBoundaryError("provider_response_too_large", outcome_unknown=True)
            if not chunk or done:
                break
        return cast(
            JsonValue,
            {
                "status": response.status,
                "content_type": content_type,
                "body_base64": base64.b64encode(parts).decode("ascii"),
            },
        )
    except ProviderBoundaryError as error:
        raise ProviderBoundaryError(
            error.code, outcome_unknown=attempted or error.outcome_unknown
        ) from None
    except TimeoutError:
        # No request byte exists before `attempted`; a connect-phase timeout with budget left
        # is a proven unsent request.
        unsent = not attempted and not connected and time.monotonic() < end
        raise ProviderBoundaryError(
            PRE_SEND_FAILURE_CODE if unsent else "provider_timeout", outcome_unknown=attempted
        ) from None
    except Exception as error:
        unsent = not attempted and not connected
        # An unsent destination refusal or connect failure keeps its own code for the ledger.
        specific = str(error) if isinstance(error, ExecutionError) else ""
        raise ProviderBoundaryError(
            (specific if specific in PRE_SEND_FAILURE_CODES else PRE_SEND_FAILURE_CODE)
            if unsent
            else "provider_response_unproven",
            outcome_unknown=attempted,
        ) from None
    finally:
        if connection is not None:
            connection.close()
        deadline.close()


class _HostStream:
    """One bounded, pull-based HTTPS stream; no body or reasoning is retained.

    DSH controls backpressure through one read callback at a time. Authority is
    checked synchronously at dispatch and by one periodic monitor while reading;
    byte delivery checks only the latched denial and local expiry. A denied or
    failed monitor shuts down the same tracked socket, including a blocked read.
    """

    def __init__(
        self,
        admission: ProviderAdmission,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
        end: float,
    ) -> None:
        self.admission, self.resolve, self.cancelled, self.end = admission, resolve, cancelled, end
        self.connection: PinnedHTTPSConnection | None = None
        self.response: HTTPResponse | None = None
        self.deadline: NetworkDeadline | None = None
        self.stop = threading.Event()
        self.monitor: threading.Thread | None = None
        self.failure: ProviderBoundaryError | None = None
        self.opened = False
        self.attempted = False
        self.finished = False
        self.terminal_received = False
        self.sequence = 0
        self.received = 0
        self.terminal = _SseTerminal()
        self.fixed_error: bytes | None = None

    def _local(self) -> None:
        if self.failure is not None:
            raise self.failure
        if self.stop.is_set() and not self.terminal_received:
            raise ProviderBoundaryError("provider_cancelled", outcome_unknown=self.attempted)
        options = self.admission.configuration.deepseek
        if options is None or options.price_valid_until <= datetime.now(UTC):
            raise ProviderBoundaryError(
                "provider_price_unavailable", outcome_unknown=self.attempted
            )
        if time.monotonic() >= self.end:
            raise ProviderBoundaryError("provider_timeout", outcome_unknown=self.attempted)

    def _current(self) -> None:
        self._local()
        if self.cancelled():
            raise ProviderBoundaryError("provider_cancelled", outcome_unknown=self.attempted)
        self._local()

    def _watch(self) -> None:
        while not self.stop.wait(_CURRENT_INTERVAL):
            try:
                self._current()
            except Exception as error:
                self.failure = ProviderBoundaryError(
                    error.code
                    if isinstance(error, ProviderBoundaryError)
                    else "provider_cancelled",
                    outcome_unknown=self.attempted,
                )
                # Reuse the deadline watchdog's base-socket shutdown. Plain
                # HTTPConnection.close() alone may leave a blocked file read alive.
                self._close()
                return

    def _close(self) -> None:
        self.stop.set()
        if self.deadline is not None:
            self.deadline._abort()
            self.deadline.close()
        if self.connection is not None:
            connection = self.connection
            self.connection = None
            connection.close()
        self.response = None
        if (
            self.monitor is not None
            and self.monitor.ident is not None
            and self.monitor is not threading.current_thread()
        ):
            # Socket shutdown happens first. A stuck authority callback must not
            # delay cancellation IPC for the whole model budget; it remains bound
            # by the existing global callback slot and absolute deadline.
            self.monitor.join(timeout=max(0.0, min(1.0, self.end - time.monotonic())))
        self.finished = True

    def _open(self, payload: JsonValue) -> JsonValue:
        require_standalone_dispatch()
        if self.opened:
            raise ProviderBoundaryError(
                "provider_duplicate_dispatch", outcome_unknown=self.attempted
            )
        self.opened = True
        if (
            getattr(self.admission.configuration, "execution_profile", None)
            != "business-analyst-max/1"
            or self.admission.business_id is None
        ):
            raise ProviderBoundaryError("provider_configuration_invalid")
        body = _wire_body(self.admission, payload, analyst_max=True)
        options = self.admission.configuration.deepseek
        assert options is not None
        self._current()
        deadline = self.deadline = NetworkDeadline(max(0.001, self.end - time.monotonic()))
        deadline.limit(
            min(
                self.end,
                time.monotonic() + (options.price_valid_until - datetime.now(UTC)).total_seconds(),
            )
        )
        host, port, address = resolve_destination(self.admission, deadline)
        self._current()
        connection = self.connection = PinnedHTTPSConnection(host, port, address, deadline)
        connection.connect()
        observe(ProviderStage.TLS_CONNECTED)
        self._current()
        secret = self.resolve().get_secret_value()
        if not secret or len(secret) > 8192 or any(not 33 <= ord(c) <= 126 for c in secret):
            raise ProviderBoundaryError("provider_credential_unavailable")
        self._current()
        deadline.remaining()
        self.attempted = True
        observe(ProviderStage.REQUEST_ENTERED)
        context = copy_context()
        self.monitor = threading.Thread(
            target=lambda: context.run(self._watch), daemon=True, name="dsh-stream-current"
        )
        self.monitor.start()
        self._local()
        connection.request(
            "POST",
            "/chat/completions",
            body=body.encode(),
            headers={
                "Content-Type": "application/json",
                "Accept": "text/event-stream",
                "Authorization": "Bearer " + secret,
            },
        )
        del secret
        # The I/O worker leaves IPC free to accept abort during writes or headers.
        response = self.response = connection.getresponse()
        observe(ProviderStage.HTTP_STATUS_RECEIVED, http_status=response.status)
        content_type = response.getheader("Content-Type", "").split(";")[0].strip().lower()
        if 400 <= response.status <= 599:
            self.fixed_error = b'{"error":{"message":"HTTP request rejected"}}'
            content_type = "application/json"
        elif response.status != 200 or content_type != "text/event-stream":
            raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
        self._current()
        return {
            "status": response.status,
            "content_type": content_type,
            "stream_id": str(self.admission.id),
        }

    def _read(self, payload: JsonValue) -> JsonValue:
        if (
            not isinstance(payload, dict)
            or set(payload) != {"stream_id", "sequence"}
            or payload["stream_id"] != str(self.admission.id)
            or type(payload["sequence"]) is not int
            or payload["sequence"] != self.sequence
            or self.response is None
            or self.finished
        ):
            raise ProviderBoundaryError(
                "provider_response_unproven", outcome_unknown=self.attempted
            )
        self._local()
        if self.fixed_error is not None:
            chunk, done = self.fixed_error, True
        else:
            chunk = self.response.read1(min(_STREAM_CHUNK, _ANALYST_WIRE_LIMIT + 1 - self.received))
            done = not chunk
            if chunk:
                if not self.received:
                    observe(ProviderStage.RESPONSE_BODY_STARTED)
                self.received += len(chunk)
                if self.received > _ANALYST_WIRE_LIMIT:
                    raise ProviderBoundaryError("provider_response_too_large", outcome_unknown=True)
                done = self.terminal.feed(chunk)
                if done:
                    observe(ProviderStage.SSE_TERMINAL_RECEIVED)
            else:
                observe(ProviderStage.RESPONSE_EOF_RECEIVED)
        self._local()
        sequence = self.sequence
        self.sequence += 1
        if done:
            self.terminal_received = True
            self._close()
            self._local()
        return {
            "sequence": sequence,
            "chunk_base64": base64.b64encode(chunk).decode("ascii"),
            "done": done,
        }

    def operation(self, operation: str, payload: JsonValue) -> JsonValue:
        try:
            if operation == "close":
                self._close()
                return None
            if operation == "poll":
                self._local()
                return None
            if operation == "http_open":
                return self._open(payload)
            if operation == "http_read":
                return self._read(payload)
            if (
                operation == "http_cancel"
                and isinstance(payload, dict)
                and payload.get("reason") in {"timeout", "cancelled"}
                and (
                    (
                        set(payload) == {"stream_id", "reason"}
                        and payload["stream_id"] == str(self.admission.id)
                    )
                    or (set(payload) == {"reason"} and self.opened and self.sequence == 0)
                )
            ):
                if not self.finished:
                    self.failure = ProviderBoundaryError(
                        "provider_timeout"
                        if payload["reason"] == "timeout"
                        else "provider_cancelled",
                        outcome_unknown=self.attempted,
                    )
                self._close()
                return {"closed": True}
            raise ProviderBoundaryError(
                "provider_response_unproven", outcome_unknown=self.attempted
            )
        except Exception as error:
            self._close()
            if self.failure is not None:
                raise self.failure from None
            if isinstance(error, ProviderBoundaryError):
                raise ProviderBoundaryError(
                    error.code, outcome_unknown=self.attempted or error.outcome_unknown
                ) from None
            if isinstance(error, TimeoutError):
                raise ProviderBoundaryError(
                    "provider_timeout", outcome_unknown=self.attempted
                ) from None
            raise ProviderBoundaryError(
                "provider_response_unproven", outcome_unknown=self.attempted
            ) from None
