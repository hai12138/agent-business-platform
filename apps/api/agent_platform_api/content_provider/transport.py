"""Embeddings through the model gateway. No probe codec, proxy, fallback or retry."""

import json
import logging
import math
from collections.abc import Callable
from typing import Protocol
from urllib.parse import urlsplit

from pydantic import SecretStr

from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.provider_boundary import model_destination_location
from agent_platform_api.provider_execution.gateway import (
    GatewayError,
    GatewayTarget,
    ModelGateway,
    api_root,
)

from .domain import BrokerError

logger = logging.getLogger(__name__)


class EmbeddingDestination(Protocol):
    @property
    def endpoint(self) -> str: ...

    @property
    def allowed_addresses(self) -> tuple[str, ...]: ...

    @property
    def deadline_seconds(self) -> int: ...


class GatewayEmbeddingTransport:
    """Embeddings through the model gateway (LiteLLM). The broker keeps its own request validation,
    budget, accounting and response validation; this only sends one bounded call and answers with
    an OpenAI `/embeddings` body."""

    def __init__(self, gateway: ModelGateway | None = None) -> None:
        self.gateway = gateway or ModelGateway()

    def send(
        self,
        admission: EmbeddingDestination,
        body: bytes,
        secret: SecretStr,
        *,
        before_send: Callable[[], float],
    ) -> bytes:
        require_standalone_dispatch()
        if len(body) > 65536:
            raise BrokerError("content_provider_invalid_request")
        remaining = before_send()
        if not math.isfinite(remaining) or remaining <= 0:
            raise BrokerError("content_provider_expired")
        try:
            request = json.loads(body)
            inputs = request["input"]
            dimensions = request.get("dimensions")
            key = secret.get_secret_value()
            if not key or len(key) > 8192 or any(not 33 <= ord(c) <= 126 for c in key):
                raise BrokerError("content_provider_denied")
            scheme = urlsplit(admission.endpoint).scheme
            local = model_destination_location(scheme, admission.allowed_addresses) == "local"
            target = GatewayTarget(
                provider=getattr(admission, "provider", "OpenAI-compatible"),
                model_id=str(getattr(admission, "upstream_model", request["model"])),
                api_base=api_root(admission.endpoint),
                model_type="Embedding",
                location="local" if local else "cloud",
                reasoning=None,
                timeout_seconds=max(1, int(min(admission.deadline_seconds, remaining))),
                approved_addresses=admission.allowed_addresses,
            )
            vectors, usage = self.gateway.embed(target, secret, inputs, dimensions=dimensions)
            if len(vectors) != len(inputs) or usage.input_tokens < 1:
                raise BrokerError("content_provider_unknown")
            return json.dumps(
                {
                    "object": "list",
                    "model": request["model"],
                    "data": [
                        {"object": "embedding", "index": index, "embedding": vector}
                        for index, vector in enumerate(vectors)
                    ],
                    "usage": {
                        "prompt_tokens": usage.input_tokens,
                        "total_tokens": usage.input_tokens,
                    },
                },
                separators=(",", ":"),
            ).encode()
        except GatewayError as error:
            logger.warning(
                "embedding_gateway_failure code=%s outcome_unknown=%s",
                error.code,
                error.outcome_unknown,
            )
            code = (
                "content_provider_denied"
                if error.code == "provider_destination_denied"
                else "content_provider_unknown"
            )
            raise BrokerError(code) from None
        except BrokerError:
            raise
        except Exception as error:
            logger.warning("embedding_transport_failure class=%s", type(error).__name__)
            raise BrokerError("content_provider_unknown") from None
