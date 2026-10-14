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
from pathlib import Path
from typing import Literal, cast

from pydantic import JsonValue, SecretStr

from agent_platform_api.persistence.connection import (
    platform_database_deadline,
    require_standalone_dispatch,
)
from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_http import ProviderUsageResult

from .deadline import NetworkDeadline
from .destination import PinnedHTTPSConnection, resolve_destination
from .domain import ProviderAdmission, ProviderClaim
from .dsh_offline import _DshExecutionTransport
from .observer import ProviderStage, observe
from .snapshot import _unique

_WIRE_LIMIT = 262144
_CALLBACK_SLOT = threading.BoundedSemaphore(1)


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
        require_standalone_dispatch()
        end = time.monotonic() + admission.configuration.timeout_seconds
        return super().run_claim(
            claim,
            admission,
            context,
            lambda: _bounded_callback(resolve, end),
            lambda: _bounded_callback(cancelled, end),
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
            return _https_exchange(admission, payload, resolve, cancelled, deadline)

        return exchange


def _https_exchange(
    admission: ProviderAdmission,
    payload: JsonValue,
    resolve: Callable[[], SecretStr],
    cancelled: Callable[[], bool],
    end: float,
) -> JsonValue:
    require_standalone_dispatch()
    config, options = admission.configuration, admission.configuration.deepseek
    if (
        options is None
        or not isinstance(payload, dict)
        or set(payload) != {"url", "method", "body"}
        or payload["url"] != "https://api.deepseek.com/chat/completions"
        or payload["url"] != config.endpoint
        or payload["method"] != "POST"
        or not isinstance(payload["body"], str)
        or len(payload["body"].encode()) > _WIRE_LIMIT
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
            }
            or wire.get("model") != admission.model_name
            or wire.get("model") != options.model
            or wire.get("stream") is not True
            or wire.get("stream_options") != {"include_usage": True}
            or wire.get("thinking") != {"type": "disabled"}
            or type(wire.get("max_tokens")) is not int
            or wire.get("max_tokens") != options.max_tokens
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

    def local_current() -> None:
        if options.price_valid_until <= datetime.now(UTC):
            raise ProviderBoundaryError("provider_price_unavailable")
        if time.monotonic() >= end:
            raise TimeoutError

    def current() -> None:
        if cancelled():
            raise ProviderBoundaryError("provider_cancelled")
        local_current()

    connection: PinnedHTTPSConnection | None = None
    attempted = False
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
        connection = PinnedHTTPSConnection(host, port, address, deadline)
        connection.connect()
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
            "/chat/completions",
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
            chunk = response.read1(min(65536, _WIRE_LIMIT + 1 - len(parts)))
            done = False
            if chunk:
                if not parts:
                    observe(ProviderStage.RESPONSE_BODY_STARTED)
                parts.extend(chunk)
                if len(parts) <= _WIRE_LIMIT:
                    done = terminal.feed(chunk)
                    if done:
                        observe(ProviderStage.SSE_TERMINAL_RECEIVED)
            else:
                observe(ProviderStage.RESPONSE_EOF_RECEIVED)
            # Observations above record received framing only. Even DONE/EOF
            # cannot return bytes to DSH until current authority is checked.
            current()
            deadline.remaining()
            if len(parts) > _WIRE_LIMIT:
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
        raise ProviderBoundaryError("provider_timeout", outcome_unknown=attempted) from None
    except Exception:
        raise ProviderBoundaryError(
            "provider_response_unproven", outcome_unknown=attempted
        ) from None
    finally:
        if connection is not None:
            connection.close()
        deadline.close()
