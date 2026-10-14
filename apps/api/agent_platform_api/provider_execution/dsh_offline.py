"""Explicit synthetic DSH integration transport; never composed by a production launcher.

The existing service owns durable claims/completions. This adapter starts a separately
network-denied process, services only its current/credential callbacks, and maps its
bounded result. Paths, bundle pin, fixture and allowed synthetic secret are mandatory.
"""

import hashlib
import hmac
import json
import os
import re
import selectors
import signal
import subprocess
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, cast

from pydantic import JsonValue, SecretStr, TypeAdapter

from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.deepseek_protocol import CONTEXT_TOKEN_CEILING, _cost
from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_http import ProviderUsageResult

from .domain import ProviderAdmission, ProviderClaim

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


class _DshExecutionTransport:
    """Shared claim/receipt/stdio mechanics; transport selection is trusted composition."""

    evidence_kind: Literal["real_provider", "synthetic_transport"] = "synthetic_transport"
    contract = "platform-dsh-model-offline/0"
    child_receives_secret = True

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
        entered = time.monotonic()
        self.last_observation = None
        self.cleanup_status = "not_started"
        config, options = admission.configuration, admission.configuration.deepseek
        if (
            config.protocol != "deepseek-chat/1"
            or options is None
            or config.endpoint != "https://api.deepseek.com/chat/completions"
            or claim.admission_id != admission.id
            or claim.owner_id != admission.owner_id
            or not isinstance(context, dict)
            or claim.context_hash != snapshot_hash(cast(dict[str, object], context))
            or (claim.source == "analyst_job") != (admission.business_id is not None)
        ):
            raise ProviderBoundaryError("provider_configuration_invalid")
        if options.price_valid_until <= datetime.now(UTC):
            raise ProviderBoundaryError("provider_price_unavailable")
        if _cost(options, CONTEXT_TOKEN_CEILING, options.max_tokens) > config.max_cost_minor_units:
            raise ProviderBoundaryError("provider_budget_insufficient")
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
            "max_output_tokens": options.max_tokens,
            "retry_limit": 0,
            "reasoning_effort": "off",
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
        receipt = self._exchange(request, resolve, cancelled, end, http=handler)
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
        if error is not None or receipt.get("transport_state") != "complete":
            code = error.get("code") if isinstance(error, dict) else None
            mapped = (
                "provider_invalid_key"
                if code == "auth_rejected"
                else "provider_rejected"
                if code
                in {"quota_exceeded", "rate_limited", "invalid_request", "provider_server_error"}
                else ("provider_timeout" if code == "timeout" else "provider_response_unproven")
            )
            raise ProviderBoundaryError(mapped, outcome_unknown=receipt["dispatch_count"] == 1)
        expected = "probe_ok" if purpose == "connection_probe" else "analyst_valid"
        if receipt.get("content_state") != expected or receipt.get("output") is None:
            raise ProviderBoundaryError("provider_response_unproven", outcome_unknown=True)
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
        if (
            prompt + completion != total
            or total > CONTEXT_TOKEN_CEILING
            or completion > options.max_tokens
            or usage.get("cache_write_tokens") not in (None, 0)
            or usage.get("reasoning_tokens") not in (None, 0)
            or options.price_valid_until <= datetime.now(UTC)
        ):
            raise ProviderBoundaryError("provider_usage_unproven", outcome_unknown=True)
        cost = _cost(options, prompt, completion)
        if cost > config.max_cost_minor_units:
            raise ProviderBoundaryError("provider_usage_unproven", outcome_unknown=True)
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
            "/usr/bin/sandbox-exec",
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
            if len(pending) > _LIMIT:
                raise ProviderBoundaryError("provider_configuration_invalid")
            selector.register(child.stdin, selectors.EVENT_WRITE)
            selector.register(child.stdout, selectors.EVENT_READ)
            incoming = bytearray()
            ready = False
            checked = 0.0
            while True:
                now = time.monotonic()
                if now >= deadline:
                    raise ProviderBoundaryError(
                        "provider_timeout", outcome_unknown=sends == 1 or credential_released
                    )
                if now - checked >= 0.1:
                    checked = now
                    if cancelled():
                        raise ProviderBoundaryError(
                            "provider_cancelled", outcome_unknown=sends == 1 or credential_released
                        )
                events = selector.select(min(0.05, deadline - now))
                for event, _mask in events:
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
                    if len(incoming) > _LIMIT:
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
                            value: JsonValue
                            if operation == "current":
                                value = not cancelled()
                            elif operation == "credential":
                                value = self._child_credential(resolve)
                            elif operation == "http" and http is not None and sends == 1:
                                value = http(message.get("payload"))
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
                if self.cleanup_status in {"signal_denied", "cleanup_unproven"}:
                    # Cleanup still blocks every result; retain a proven timeout cause
                    # separately from the unproven process exit, without permitting retry.
                    raise ProviderBoundaryError(
                        "provider_timeout" if timed_out else "provider_offline_cleanup_unproven",
                        outcome_unknown=True,
                    )


class DshOfflineExecutionTransport(_DshExecutionTransport):
    """Synthetic-only compatibility entry; retains its credential and OS network fences."""
