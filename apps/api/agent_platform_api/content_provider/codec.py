"""Exact input bytes/order are preserved; duplicate object keys are never last-write-wins."""

import json
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from .domain import Admission, BrokerError, Envelope, Usage, canonical, sha


def _object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    value: dict[str, Any] = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate_key")
        value[key] = item
    return value


def _constant(value: str) -> None:
    raise ValueError("nonfinite_number")


def decode(raw: bytes, limit: int) -> dict[str, Any]:
    try:
        if type(raw) is not bytes or not 0 < len(raw) <= limit:
            raise ValueError
        parsed = json.loads(
            raw.decode("utf-8", errors="strict"),
            object_pairs_hook=_object,
            parse_constant=_constant,
        )
        if not isinstance(parsed, dict):
            raise ValueError
        return parsed
    except (ValueError, TypeError, UnicodeError, RecursionError):
        raise BrokerError("content_provider_invalid_request") from None


@dataclass(frozen=True)
class EmbeddingRequest:
    digest: str
    envelope: Envelope
    upstream: bytes = field(repr=False)


def request(raw: bytes, admission: Admission) -> EmbeddingRequest:
    try:
        value = decode(raw, 65536)
        if set(value) not in ({"model", "input"}, {"model", "input", "dimensions"}):
            raise ValueError
        if value["model"] != admission.engine_model_handle:
            raise ValueError
        if "dimensions" in value and (
            type(value["dimensions"]) is not int or value["dimensions"] != admission.dimensions
        ):
            raise ValueError
        inputs = value["input"]
        if not isinstance(inputs, list) or not 1 <= len(inputs) <= 16:
            raise ValueError
        if any(type(s) is not str or not s or len(s.encode("utf-8")) > 8192 for s in inputs):
            raise ValueError
        size = sum(len(s.encode("utf-8")) for s in inputs)
        if size > 32768:
            raise ValueError
        if admission.context.purpose == "query_embedding" and (
            len(inputs) != 1 or len(inputs[0]) > 500 or size > 2000
        ):
            raise ValueError
        envelope_digest = sha(canonical(inputs))
        envelope = next((e for e in admission.envelopes if e.digest == envelope_digest), None)
        if envelope is None or (envelope.input_bytes, envelope.items) != (size, len(inputs)):
            raise ValueError
        normalized = {
            "model": admission.engine_model_handle,
            "input": inputs,
            "dimensions": admission.dimensions,
        }
        upstream = {**normalized, "model": admission.upstream_model}
        return EmbeddingRequest(sha(canonical(normalized)), envelope, canonical(upstream))
    except (ValueError, TypeError, UnicodeError, KeyError, OverflowError):
        raise BrokerError("content_provider_invalid_request") from None


@dataclass(frozen=True)
class EmbeddingResponse:
    raw: bytes = field(repr=False)
    usage: Usage


def response(raw: bytes, admission: Admission, items: int) -> EmbeddingResponse:
    return validated_response(
        raw,
        upstream_model=admission.upstream_model,
        dimensions=admission.dimensions,
        engine_model=admission.engine_model_handle,
        items=items,
        cost=admission.policy.cost,
    )


def validated_response(
    raw: bytes,
    *,
    upstream_model: str,
    dimensions: int,
    engine_model: str,
    items: int,
    cost: Callable[[int], int],
) -> EmbeddingResponse:
    """Shared wire validation; each execution protocol retains its own authority/accounting."""
    try:
        value = decode(raw, 4194304)
        if set(value) - {"object", "data", "model", "usage", "id"}:
            raise ValueError
        if value.get("object") != "list" or value.get("model") != upstream_model:
            raise ValueError
        data, usage = value["data"], value["usage"]
        if not isinstance(data, list) or len(data) != items or not isinstance(usage, dict):
            raise ValueError
        if set(usage) not in ({"total_tokens"}, {"prompt_tokens", "total_tokens"}):
            raise ValueError
        if any(type(usage[k]) is not int or not 1 <= usage[k] <= 10**12 for k in usage):
            raise ValueError
        if "prompt_tokens" in usage and usage["prompt_tokens"] != usage["total_tokens"]:
            raise ValueError
        for index, row in enumerate(data):
            if not isinstance(row, dict) or set(row) != {"object", "index", "embedding"}:
                raise ValueError
            if (
                row["object"] != "embedding"
                or type(row["index"]) is not int
                or row["index"] != index
            ):
                raise ValueError
            vector = row["embedding"]
            if not isinstance(vector, list) or len(vector) != dimensions:
                raise ValueError
            if any(type(v) not in (int, float) or not math.isfinite(v) for v in vector):
                raise ValueError
        request_id = value.get("id")
        if request_id is not None and (
            not isinstance(request_id, str)
            or not request_id
            or len(request_id) > 200
            or any(ord(c) < 32 for c in request_id)
        ):
            raise ValueError
        measured = Usage(
            input_tokens=usage["total_tokens"],
            total_tokens=usage["total_tokens"],
            cost_minor=cost(usage["total_tokens"]),
            provider_request_id=request_id,
        )
        # Return only validated bounded vectors, no upstream metadata or credential-bearing errors.
        exposed = {
            "object": "list",
            "model": engine_model,
            "data": data,
            "usage": {
                "prompt_tokens": usage["total_tokens"],
                "total_tokens": usage["total_tokens"],
            },
        }
        encoded = canonical(exposed)
        if len(encoded) > 4194304:
            raise ValueError
        return EmbeddingResponse(encoded, measured)
    except (BrokerError, ValueError, TypeError, KeyError, OverflowError):
        raise BrokerError("content_provider_invalid_response") from None
