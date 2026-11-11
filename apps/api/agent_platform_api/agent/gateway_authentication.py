"""Authenticated Gateway transport only; the stored Invocation owns all execution authority."""

import hashlib
import hmac
import json
import re
import time
from collections.abc import Callable, Mapping
from typing import Literal
from uuid import UUID

from agent_platform_api.business.domain import Definition


class ForwardingAuthenticationError(ValueError):
    def __init__(self) -> None:
        super().__init__("gateway_forwarding_denied")


class VerifiedForward(Definition):
    invocation_ref: UUID
    execution_id: UUID
    trace_id: UUID
    mode: Literal["query", "action"]


def _closed_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    value = dict(pairs)
    if len(value) != len(pairs):
        raise ValueError("duplicate_field")
    return value


class GatewayForwardVerifier:
    """The independently provisioned key authenticates one fixed callback direction/route."""

    def __init__(self, key: bytes, *, clock: Callable[[], float] = time.time) -> None:
        if not isinstance(key, bytes) or len(key) != 32:
            raise ValueError("256_bit_forwarding_key_required")
        self._key, self._clock = key, clock

    def verify(self, body: bytes, headers: Mapping[str, str]) -> VerifiedForward:
        try:
            if not 0 < len(body) <= 4096:
                raise ValueError("body_size")
            values: dict[str, str] = {}
            for name, value in headers.items():
                name = name.lower()
                if name.startswith("x-platform-"):
                    if name in values:
                        raise ValueError("duplicate_header")
                    values[name] = value
            timestamp = values["x-platform-forward-timestamp"]
            signature = values["x-platform-forward-signature"]
            if (
                not re.fullmatch(r"[0-9]{10}", timestamp)
                or abs(self._clock() - int(timestamp)) > 30
            ):
                raise ValueError("timestamp")
            if not re.fullmatch(r"[0-9a-f]{64}", signature):
                raise ValueError("signature")
            canonical = "\n".join(
                (
                    "platform-dsh-forward/1",
                    timestamp,
                    "POST",
                    "/internal/agent-invocations/execute",
                    values["x-platform-execution-id"],
                    values["x-platform-trace-id"],
                    values["x-platform-invocation-mode"],
                    hashlib.sha256(body).hexdigest(),
                )
            ).encode()
            expected = hmac.new(self._key, canonical, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, signature):
                raise ValueError("signature")
            payload = json.loads(body, object_pairs_hook=_closed_object)
            if not isinstance(payload, dict) or set(payload) != {"invocation_ref"}:
                raise ValueError("closed_body")
            return VerifiedForward.model_validate(
                {
                    "invocation_ref": payload["invocation_ref"],
                    "execution_id": values["x-platform-execution-id"],
                    "trace_id": values["x-platform-trace-id"],
                    "mode": values["x-platform-invocation-mode"],
                }
            )
        except (ValueError, KeyError, TypeError, IndexError, UnicodeError) as error:
            raise ForwardingAuthenticationError() from error
