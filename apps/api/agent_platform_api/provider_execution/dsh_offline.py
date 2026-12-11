"""Explicit synthetic DSH integration transport; never composed by a production launcher.

The existing service owns durable claims/completions. This adapter starts a separately
network-denied process, services only its current/credential callbacks, and maps its
bounded result. Paths, bundle pin, fixture and allowed synthetic secret are mandatory.
"""

import hashlib
import hmac
import json
import os
import queue
import re
import selectors
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from contextvars import copy_context
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

from pydantic import JsonValue, SecretStr, TypeAdapter

from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.deepseek_protocol import _cost
from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_http import ProviderUsageResult

from .domain import SANDBOX_UNAVAILABLE_CODE, ProviderAdmission, ProviderClaim
from .observer import observe_dsh_boundary, observe_dsh_receipt

_LIMIT = 524288
_PROFILE = "(version 1)\n(allow default)\n(deny network*)\n"


def _encoded(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n"
    ).encode()


def _count(value: object) -> bool:
    return type(value) is int and 0 <= value <= 1_000_000_000


def _finish_process(
    child: subprocess.Popen[bytes], *, terminal_received: bool, deadline: float
) -> str:
    """Observe normal exit first; never work around an OS signal rejection."""
    if terminal_received:
        try:
            status = child.wait(timeout=max(0.0, min(1.0, deadline - time.monotonic())))
            return "natural_exit" if status == 0 else "cleanup_unproven"
        except subprocess.TimeoutExpired:
            pass
    polled_status = child.poll()
    if polled_status is not None:
        return "natural_exit" if polled_status == 0 else "cleanup_unproven"
    try:
        # This PID is the session/group created for this single offline invocation.
        os.killpg(child.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    except PermissionError:
        return "signal_denied"
    except OSError:
        return "cleanup_unproven"
    try:
        child.wait(timeout=max(0.0, min(1.0, deadline - time.monotonic())))
    except subprocess.TimeoutExpired:
        return "cleanup_unproven"
    return "terminated"


# Largest output bounds the pinned DSH host accepts (host regression H17): 393216 in
# general, 65536 in maximum-reasoning mode (it refuses 65537). These are the model maxima.
DSH_MAX_OUTPUT_TOKENS = 393216
DSH_MAX_REASONING_OUTPUT_TOKENS = 65536


def dsh_model_sandbox_available() -> bool:
    """macOS (libsandbox proof) or a Linux container whose launcher runs the child in the
    network-less `dsh-sandbox` container (os-proof.mjs checks that namespace)."""
    return sys.platform == "darwin" or (
        sys.platform.startswith("linux") and bool(os.environ.get("PLATFORM_SANDBOX_EXEC"))
    )


class _DshExecutionTransport:
    """Shared claim/receipt/stdio mechanics; transport selection is trusted composition."""

    evidence_kind: Literal["real_provider", "synthetic_transport"] = "synthetic_transport"
    contract = "platform-dsh-model-offline/0"
    child_receives_secret = True
    pre_send_code: str | None = None

    def __init__(
        self,
        *,
        node: Path,
        runner: Path,
        bundle: Path,
        bundle_sha256: str,
        python: Path,
        index_root: Path,
        fixture: dict[str, JsonValue],
        allowed_credential: str,
    ) -> None:
        paths = (node, runner, bundle, python, index_root)
        if not all(isinstance(path, Path) and path.is_absolute() for path in paths):
            raise ValueError("offline_absolute_paths_required")
        if not re.fullmatch(r"[a-f0-9]{64}", bundle_sha256):
            raise ValueError("offline_bundle_pin_required")
        if not re.fullmatch(r"(?:synthetic|fixture)-[!-~]{1,240}", allowed_credential):
            raise ValueError("offline_synthetic_credential_required")
        self.node, self.runner, self.bundle, self.python = node, runner, bundle, python
        self.bundle_sha256, self.index_root = bundle_sha256, index_root
        self.fixture = json.loads(_encoded(fixture))
        self._allowed_credential = allowed_credential
        self.sent = 0
        self.last_observation: dict[str, JsonValue] | None = None
        self.cleanup_status = "not_started"

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        try:
            return self._run_claim(claim, admission, context, resolve, cancelled)
        except ProviderBoundaryError as error:
            observe_dsh_boundary(error.code, self.cleanup_status)
            raise

    def _run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        if not dsh_model_sandbox_available():
            # The child would fail its sandbox proof and report only `runner_failed`.
            raise ProviderBoundaryError(SANDBOX_UNAVAILABLE_CODE)
        entered = time.monotonic()
        self.last_observation = None
        self.pre_send_code = None
        self.cleanup_status = "not_started"
        config, options = admission.configuration, admission.configuration.deepseek
        analyst_max = getattr(config, "execution_profile", None) == "business-analyst-max/1"
        if (
            config.protocol != "deepseek-chat/1"
            or options is None
            or config.endpoint != "https://api.deepseek.com/chat/completions"
            or claim.admission_id != admission.id
            or claim.owner_id != admission.owner_id
            or not isinstance(context, dict)
            or claim.context_hash != snapshot_hash(cast(dict[str, object], context))
            or (claim.source == "analyst_job") != (admission.business_id is not None)
            or analyst_max
            and claim.source != "analyst_job"
        ):
            raise ProviderBoundaryError("provider_configuration_invalid")
        if options.price_valid_until <= datetime.now(UTC):
            raise ProviderBoundaryError("provider_price_unavailable")
        purpose = "connection_probe" if claim.source == "connection_test" else "analyst_generation"
        snapshot: dict[str, JsonValue] = {
            "owner_id": str(admission.owner_id),
            "registry_id": str(admission.registry_id),
            "credential_generation": str(admission.credential_generation),
            "policy_id": str(admission.policy_id),
            "registry_revision": admission.registry_revision,
            "policy_revision": admission.policy_revision,
            "provider": "deepseek-official",
            "model": admission.model_name,
            "base_url": "https://api.deepseek.com",
            "protocol": "chat-completions",
            "timeout_ms": config.timeout_seconds * 1000,
            # The pinned host requires an explicit bound; without a model-specific value the
            # model maximum the host accepts is used, never a platform cap.
            "max_output_tokens": options.max_tokens
            or (DSH_MAX_REASONING_OUTPUT_TOKENS if analyst_max else DSH_MAX_OUTPUT_TOKENS),
            "retry_limit": 0,
            "reasoning_effort": "max" if analyst_max else "off",
            "wire_stream": True,
        }
        request: dict[str, JsonValue] = {
            "contract": self.contract,
            "execution_id": str(claim.source_id),
            "source_id": str(claim.source_id),
            "purpose": purpose,
            "snapshot": snapshot,
            "input": {"kind": "connection_probe"}
            if purpose == "connection_probe"
            else {"kind": "analyst_context", "context": context},
        }
        end = entered + config.timeout_seconds
        handler = self._http_handler(admission, resolve, cancelled, end)
        stream = self._stream_handler(admission, resolve, cancelled, end) if analyst_max else None
        receipt = self._exchange(request, resolve, cancelled, end, http=handler, stream=stream)
        observe_dsh_receipt(receipt, self.cleanup_status)
        if time.monotonic() >= entered + config.timeout_seconds:
            raise ProviderBoundaryError("provider_timeout", outcome_unknown=True)
        self.last_observation = {
            **{key: value for key, value in receipt.items() if key != "output"},
            "cleanup_status": self.cleanup_status,
        }
        if (
            receipt.get("contract") != request["contract"]
            or receipt.get("execution_id") != str(claim.source_id)
            or receipt.get("source_id") != str(claim.source_id)
            or receipt.get("purpose") != purpose
            or receipt.get("snapshot_hash") != snapshot_hash(cast(dict[str, object], snapshot))
            or receipt.get("evidence_kind") != self.evidence_kind
            or receipt.get("dispatch_count") not in (0, 1)
        ):
            raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
        error = receipt.get("error")
        truncated = (
            # CR-DEMO-19 C: a finished, metered call stopped by the output bound. Usage is
            # still proved below; the verdict carries no model text.
            analyst_max
            and receipt["dispatch_count"] == 1
            and receipt.get("transport_state") == "complete"
            and receipt.get("finish_reason") == "max_tokens"
            and receipt.get("content_state") == "invalid"
            and receipt.get("output") is None
            and error == {"stage": "content", "code": "invalid_content", "http_status": None}
        )
        if truncated:
            output: JsonValue = {"kind": "content_rejected", "code": "truncated", "problems": []}
        elif error is not None or receipt.get("transport_state") != "complete":
            code = error.get("code") if isinstance(error, dict) else None
            mapped = (
                "provider_invalid_key"
                if code == "auth_rejected"
                else "provider_rejected"
                if code
                in {"quota_exceeded", "rate_limited", "invalid_request", "provider_server_error"}
                else (
                    "provider_timeout"
                    if code == "timeout"
                    # Only a platform-side pre-send refusal recorded by our own handler is used.
                    else self.pre_send_code
                    if receipt["dispatch_count"] == 0 and self.pre_send_code
                    else "provider_response_unproven"
                )
            )
            raise ProviderBoundaryError(mapped, outcome_unknown=receipt["dispatch_count"] == 1)
        expected = "probe_ok" if purpose == "connection_probe" else "analyst_valid"
        if truncated:
            if receipt.get("output_hash") is not None:
                raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
        elif receipt.get("content_state") != expected or receipt.get("output") is None:
            raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
        else:
            output = receipt["output"]
            if len(_encoded(output)) - 1 > config.max_output_bytes:
                raise ProviderBoundaryError("provider_response_too_large", outcome_unknown=True)
            if receipt.get("output_hash") != snapshot_hash({"output": output}):
                raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
        usage = receipt.get("usage")
        if receipt.get("usage_state") != "reported" or not isinstance(usage, dict):
            raise ProviderBoundaryError("provider_usage_unproven", outcome_unknown=True)
        uncached, cached, completion, total = (
            usage.get("input_uncached_tokens"),
            usage.get("cache_read_tokens"),
            usage.get("output_tokens"),
            usage.get("total_tokens"),
        )
        if not all(_count(value) for value in (uncached, cached, completion, total)):
            raise ProviderBoundaryError("provider_usage_unproven", outcome_unknown=True)
        uncached, cached, completion, total = (
            cast(int, uncached),
            cast(int, cached),
            cast(int, completion),
            cast(int, total),
        )
        prompt = uncached + cached
        reasoning = usage.get("reasoning_tokens")
        if (
            prompt + completion != total
            or completion < 0
            or usage.get("cache_write_tokens") not in (None, 0)
            or (
                reasoning is not None
                and (not _count(reasoning) or cast(int, reasoning) > completion)
            )
            or not analyst_max
            and reasoning not in (None, 0)
            or options.price_valid_until <= datetime.now(UTC)
        ):
            raise ProviderBoundaryError("provider_usage_unproven", outcome_unknown=True)
        cost = _cost(options, prompt, completion)
        if cancelled():
            raise ProviderBoundaryError("provider_cancelled", outcome_unknown=True)
        if time.monotonic() >= entered + config.timeout_seconds:
            raise ProviderBoundaryError("provider_timeout", outcome_unknown=True)
        return ProviderUsageResult(
            output,
            cost,
            prompt,
            completion,
            content_kind="connection_probe" if purpose == "connection_probe" else "analyst",
        )

    def _http_handler(
        self,
        admission: ProviderAdmission,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
        deadline: float,
    ) -> Callable[[JsonValue], JsonValue] | None:
        return None

    def _stream_handler(
        self,
        admission: ProviderAdmission,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
        deadline: float,
    ) -> Callable[[str, JsonValue], JsonValue] | None:
        return None

    def _start_frame(self, request: dict[str, JsonValue]) -> dict[str, JsonValue]:
        return {"type": "start", "request": request, "fixture": self.fixture}

    def _child_credential(self, resolve: Callable[[], SecretStr]) -> JsonValue:
        material = resolve().get_secret_value()
        if not hmac.compare_digest(material, self._allowed_credential):
            raise ProviderBoundaryError("provider_offline_credential_rejected")
        return material

    def _exchange(
        self,
        request: dict[str, JsonValue],
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
        deadline: float,
        *,
        http: Callable[[JsonValue], JsonValue] | None = None,
        stream: Callable[[str, JsonValue], JsonValue] | None = None,
    ) -> dict[str, JsonValue]:
        validation = self.runner.parent
        profile = validation / "deny-network.sb"
        if (
            profile.read_text() != _PROFILE
            or hashlib.sha256(self.bundle.read_bytes()).hexdigest() != self.bundle_sha256
        ):
            raise ProviderBoundaryError("provider_offline_pin_invalid")
        self.index_root.mkdir(parents=True, exist_ok=True)
        env = {
            "PATH": "/usr/bin:/bin:/usr/sbin:/sbin",
            "PYTHONNOUSERSITE": "1",
            "PYTHONPATH": os.pathsep.join(
                (str(validation), str(Path(__file__).resolve().parents[2]))
            ),
            "OFFLINE_PYTHON": str(self.python),
            "OFFLINE_CANONICAL": str(validation / "canonical_hash.py"),
        }
        command = [
            os.environ.get("PLATFORM_SANDBOX_EXEC") or "/usr/bin/sandbox-exec",
            "-f",
            str(profile),
            str(self.node),
            str(self.runner),
            str(self.bundle),
            self.bundle_sha256,
            str(self.python),
            str(self.index_root / (str(request["execution_id"]) + ".json")),
        ]
        sends = 0
        credential_released = False
        terminal_received = False
        timed_out = False
        child = None
        selector = selectors.DefaultSelector()
        read_jobs: queue.Queue[tuple[int, str, JsonValue] | None] = queue.Queue(maxsize=1)
        read_results: queue.Queue[tuple[int, JsonValue, BaseException | None]] = queue.Queue(
            maxsize=1
        )
        reader: threading.Thread | None = None
        reader_stopped = threading.Event()
        wake_read: int | None = None
        pending_pull = False
        frame_limit = 1048576 if stream is not None else _LIMIT
        try:
            child = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                env=env,
                start_new_session=True,
            )
            assert child.stdin is not None and child.stdout is not None
            os.set_blocking(child.stdin.fileno(), False)
            os.set_blocking(child.stdout.fileno(), False)
            pending = bytearray(_encoded(self._start_frame(request)))
            if len(pending) > frame_limit:
                raise ProviderBoundaryError("provider_configuration_invalid")
            selector.register(child.stdin, selectors.EVENT_WRITE)
            selector.register(child.stdout, selectors.EVENT_READ)
            if stream is not None:
                wake_read, wake_write = os.pipe()
                os.set_blocking(wake_read, False)
                selector.register(wake_read, selectors.EVENT_READ)
                context = copy_context()

                def read_stream() -> None:
                    try:
                        while not reader_stopped.is_set() and (job := read_jobs.get()) is not None:
                            identity, operation, payload = job
                            value: JsonValue = None
                            failure: BaseException | None = None
                            try:
                                assert stream is not None
                                value = stream(operation, payload)
                            except BaseException as error:
                                failure = error
                            read_results.put_nowait((identity, value, failure))
                            try:
                                os.write(wake_write, b"x")
                            except OSError:
                                return
                    finally:
                        os.close(wake_write)

                reader = threading.Thread(
                    target=lambda: context.run(read_stream), daemon=True, name="dsh-stream-read"
                )
                reader.start()
            incoming = bytearray()
            ready = False
            checked = 0.0
            while True:
                now = time.monotonic()
                if now >= deadline:
                    raise ProviderBoundaryError(
                        "provider_timeout", outcome_unknown=sends == 1 or credential_released
                    )
                if stream is not None:
                    stream("poll", None)
                elif now - checked >= 0.1:
                    checked = now
                    if cancelled():
                        raise ProviderBoundaryError(
                            "provider_cancelled", outcome_unknown=sends == 1 or credential_released
                        )
                events = selector.select(min(0.05, deadline - now))
                for event, _mask in events:
                    if wake_read is not None and event.fileobj == wake_read:
                        os.read(wake_read, 1)
                        identity, value, failure = read_results.get_nowait()
                        pending_pull = False
                        if failure is not None:
                            raise failure
                        pending.extend(_encoded({"type": "reply", "id": identity, "value": value}))
                        if child.stdin not in [key.fileobj for key in selector.get_map().values()]:
                            selector.register(child.stdin, selectors.EVENT_WRITE)
                        continue
                    if event.fileobj is child.stdin:
                        count = os.write(child.stdin.fileno(), pending)
                        del pending[:count]
                        if not pending:
                            selector.unregister(child.stdin)
                        continue
                    chunk = os.read(child.stdout.fileno(), 65536)
                    if not chunk:
                        raise ProviderBoundaryError(
                            "provider_response_unproven",
                            outcome_unknown=sends == 1 or credential_released,
                        )
                    incoming.extend(chunk)
                    if len(incoming) > frame_limit:
                        raise ProviderBoundaryError(
                            "provider_response_unproven",
                            outcome_unknown=sends == 1 or credential_released,
                        )
                    while b"\n" in incoming:
                        line, _, remaining = incoming.partition(b"\n")
                        incoming = bytearray(remaining)
                        message = json.loads(line)
                        kind = message.get("type")
                        if (
                            kind == "ready"
                            and not ready
                            and message.get("sandbox") is True
                            and message.get("bundle_sha256") == self.bundle_sha256
                        ):
                            ready = True
                        elif kind == "callback" and ready:
                            operation = message.get("operation")
                            value = None
                            if operation == "current":
                                value = not cancelled()
                            elif operation == "credential":
                                value = self._child_credential(resolve)
                            elif operation == "http" and http is not None and sends == 1:
                                value = http(message.get("payload"))
                            elif (
                                operation in {"http_open", "http_read", "http_cancel"}
                                and stream is not None
                                and sends == 1
                            ):
                                if operation in {"http_open", "http_read"}:
                                    if pending_pull or type(message.get("id")) is not int:
                                        raise ProviderBoundaryError(
                                            "provider_response_unproven", outcome_unknown=True
                                        )
                                    pending_pull = True
                                    read_jobs.put_nowait(
                                        (message["id"], operation, message.get("payload"))
                                    )
                                    continue
                                value = stream(operation, message.get("payload"))
                            else:
                                raise ProviderBoundaryError(
                                    "provider_response_unproven",
                                    outcome_unknown=sends == 1 or credential_released,
                                )
                            if time.monotonic() >= deadline:
                                raise ProviderBoundaryError(
                                    "provider_timeout",
                                    outcome_unknown=sends == 1 or credential_released,
                                )
                            pending.extend(
                                _encoded({"type": "reply", "id": message.get("id"), "value": value})
                            )
                            # Lost IPC after handing off a secret cannot prove no dispatch.
                            # A complete verified receipt may still explicitly prove not_sent.
                            if operation == "credential" and self.child_receives_secret:
                                credential_released = True
                            del value
                            if child.stdin not in [
                                key.fileobj for key in selector.get_map().values()
                            ]:
                                selector.register(child.stdin, selectors.EVENT_WRITE)
                        elif (
                            kind == "dispatch"
                            and ready
                            and sends == 0
                            and message.get("count") == 1
                        ):
                            sends = 1
                            self.sent += 1
                        elif (
                            kind == "result" and ready and isinstance(message.get("receipt"), dict)
                        ):
                            if message["receipt"].get("dispatch_count") != sends:
                                raise ProviderBoundaryError(
                                    "provider_response_unproven",
                                    outcome_unknown=sends == 1 or credential_released,
                                )
                            parsed: JsonValue = TypeAdapter(JsonValue).validate_python(
                                message["receipt"]
                            )
                            assert isinstance(parsed, dict)
                            terminal_received = True
                            self.last_observation = {
                                key: value for key, value in parsed.items() if key != "output"
                            }
                            return parsed
                        elif kind == "failure" and not ready:
                            # No `ready` means the child's own sandbox proof or start-up failed:
                            # nothing was dispatched.
                            raise ProviderBoundaryError(SANDBOX_UNAVAILABLE_CODE)
                        elif kind == "refusal" and ready:
                            terminal_received = True
                            code = (
                                "provider_timeout"
                                if message.get("code") == "timeout"
                                else "provider_response_unproven"
                            )
                            raise ProviderBoundaryError(
                                code, outcome_unknown=sends == 1 or credential_released
                            )
                        else:
                            raise ProviderBoundaryError(
                                "provider_response_unproven",
                                outcome_unknown=sends == 1 or credential_released,
                            )
        except ProviderBoundaryError as error:
            timed_out = error.code == "provider_timeout"
            if credential_released and not error.outcome_unknown:
                raise ProviderBoundaryError(error.code, outcome_unknown=True) from None
            raise
        except Exception:
            raise ProviderBoundaryError(
                "provider_response_unproven", outcome_unknown=sends == 1 or credential_released
            ) from None
        finally:
            selector.close()
            reader_stopped.set()
            stream_cleanup_failed = False
            if stream is not None:
                try:
                    stream("close", None)
                except Exception:
                    stream_cleanup_failed = True
                try:
                    read_jobs.put_nowait(None)
                except queue.Full:
                    pass
            if reader is not None and reader.ident is not None:
                reader.join(timeout=max(0.0, deadline - time.monotonic()))
                stream_cleanup_failed = stream_cleanup_failed or reader.is_alive()
            if wake_read is not None:
                os.close(wake_read)
            if child is not None:
                try:
                    self.cleanup_status = _finish_process(
                        child, terminal_received=terminal_received, deadline=deadline
                    )
                except OSError:
                    self.cleanup_status = "cleanup_unproven"
                finally:
                    for pipe in (child.stdin, child.stdout):
                        if pipe:
                            try:
                                pipe.close()
                            except OSError:
                                self.cleanup_status = "cleanup_unproven"
                    if self.last_observation is not None:
                        self.last_observation["cleanup_status"] = self.cleanup_status
                if stream_cleanup_failed or self.cleanup_status in {
                    "signal_denied",
                    "cleanup_unproven",
                }:
                    if self.last_observation is not None:
                        observe_dsh_receipt(self.last_observation, self.cleanup_status)
                    # Cleanup still blocks every result; retain a proven timeout cause
                    # separately from the unproven process exit, without permitting retry.
                    raise ProviderBoundaryError(
                        "provider_timeout" if timed_out else "provider_offline_cleanup_unproven",
                        outcome_unknown=True,
                    )


class DshOfflineExecutionTransport(_DshExecutionTransport):
    """Synthetic-only compatibility entry; retains its credential and OS network fences."""
