"""Repeatable embedding workloads using normal budget/command records and one possible send."""

import logging
from collections.abc import Callable
from hmac import compare_digest
from typing import Protocol
from uuid import UUID, uuid4

from pydantic import SecretStr

from agent_platform_api.content_provider.codec import decode, validated_response
from agent_platform_api.content_provider.domain import BrokerError, canonical, sha
from agent_platform_api.content_provider.transport import EmbeddingDestination
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .execution_domain import (
    DispatchPlan,
    DispatchResult,
    ExecutionBudget,
    ExecutionCommand,
    ExecutionError,
)
from .execution_repository import PostgresKnowledgeExecution

logger = logging.getLogger(__name__)


class ExecutionAuthority(Protocol):
    def require(self, command: ExecutionCommand, budget: ExecutionBudget) -> None:
        """Current source/caller rights and separate budget-owner model/credential authority."""
        ...

    def inputs(self, command: ExecutionCommand, inputs: tuple[str, ...]) -> None:
        """Attribute process input to retained sources; query input to the exact command."""
        ...

    def secret(self, budget: ExecutionBudget) -> SecretStr: ...


class EmbeddingTransport(Protocol):
    def send(
        self,
        admission: EmbeddingDestination,
        body: bytes,
        secret: SecretStr,
        *,
        before_send: Callable[[], float],
    ) -> bytes: ...


class NormalKnowledgeBroker:
    """Only installed identity can choose the active command; callers cannot provide its ID."""

    def __init__(
        self,
        repository: PostgresKnowledgeExecution,
        *,
        engine_id: UUID,
        token_sha256: str,
        model_handle: str,
        authority: ExecutionAuthority,
        transport: EmbeddingTransport,
    ) -> None:
        if (
            len(token_sha256) != 64
            or any(c not in "0123456789abcdef" for c in token_sha256)
            or not model_handle
            or len(model_handle) > 200
        ):
            raise ValueError("invalid_knowledge_engine_identity")
        self.repository, self.engine_id = repository, engine_id
        self.token_sha256, self.model_handle = token_sha256, model_handle
        self.authority, self.transport = authority, transport

    def _inputs(
        self, raw: bytes, command: ExecutionCommand, budget: ExecutionBudget
    ) -> tuple[str, ...]:
        value = decode(raw, 65536)
        if set(value) not in ({"model", "input"}, {"model", "input", "dimensions"}):
            raise BrokerError("content_provider_invalid_request")
        inputs = value.get("input")
        if (
            value.get("model") != self.model_handle
            or (
                "dimensions" in value
                and (
                    type(value["dimensions"]) is not int
                    or value["dimensions"] != budget.model.dimensions
                )
            )
            or not isinstance(inputs, list)
            or not 1 <= len(inputs) <= 16
            or any(
                type(item) is not str or not item or len(item.encode("utf-8")) > 8192
                for item in inputs
            )
            or sum(len(item.encode("utf-8")) for item in inputs) > 32768
        ):
            raise BrokerError("content_provider_invalid_request")
        result = tuple(inputs)
        if command.kind == "retrieve" and result != (command.query,):
            raise BrokerError("content_provider_invalid_request")
        self.authority.inputs(command, result)
        return result

    def execute(self, token: SecretStr, engine: UUID, raw: bytes, trace_id: UUID) -> bytes:
        require_standalone_dispatch()
        if engine != self.engine_id or not compare_digest(
            sha(token.get_secret_value().encode()), self.token_sha256
        ):
            raise BrokerError("content_provider_denied")
        try:
            return self._execute(raw)
        except ExecutionError as error:
            logger.warning("knowledge_embedding_refused code=%s", error.code)
            code = (
                "content_provider_unknown" if "unknown" in error.code else "content_provider_denied"
            )
            raise BrokerError(code) from None

    def _execute(self, raw: bytes) -> bytes:
        repo = self.repository
        with repo.transaction():
            command = repo.active(self.engine_id)
            if command is None:
                raise ExecutionError("knowledge_workload_inactive")
            budget = repo.budget(command.budget_id)
            self.authority.require(command, budget)
            inputs = self._inputs(raw, command, budget)
            upstream = canonical(
                {
                    "model": budget.model.upstream_model,
                    "input": list(inputs),
                    "dimensions": budget.model.dimensions,
                }
            )
            request_digest = sha(upstream)
            origin = repo.embedding_origin(command, budget, request_digest)
            if origin is not None:
                # Exact installed configuration + ordered input is global across commands.
                # A stale engine callback can only read its retained original, never charge
                # the current command for the same request a second time.
                reused_body = repo.reuse_embedding(command, origin.id)
                if decode(reused_body, 8 * 1024 * 1024).get("model") != self.model_handle:
                    raise ExecutionError("knowledge_embedding_binding_changed")
                return reused_body
            draft = DispatchPlan(
                id=uuid4(),
                command_id=command.id,
                step="embedding:" + request_digest,
                kind="embedding",
                request_digest=request_digest,
                input_bytes=sum(len(item.encode()) for item in inputs),
                max_tokens=budget.limit.request_max_tokens,
                max_cost_minor=budget.model.cost(budget.limit.request_max_tokens),
                created_at=repo.now(),
            )
            reserved = repo.reserve(draft, upstream)
            retained = repo.result(reserved.id)
            if retained:
                value, retained_body = retained
                if value.disposition != "succeeded" or retained_body is None:
                    raise ExecutionError("knowledge_dispatch_unknown")
                return retained_body
            if not repo.claim(reserved.id):
                raise ExecutionError("knowledge_dispatch_unknown")
        # Reservation + claim have committed. No external I/O occurs in the application transaction.
        try:

            def before_send() -> float:
                with repo.transaction():
                    if repo.active(self.engine_id) != command:
                        raise ExecutionError("knowledge_workload_inactive")
                    self.authority.require(command, budget)
                    remaining = (budget.expires_at - repo.now()).total_seconds()
                    if remaining <= 0:
                        raise ExecutionError("knowledge_budget_expired")
                    return min(float(budget.model.deadline_seconds), remaining)

            before_send()
            secret = self.authority.secret(budget)
            raw = self.transport.send(budget.model, upstream, secret, before_send=before_send)
            response = validated_response(
                raw,
                upstream_model=budget.model.upstream_model,
                dimensions=budget.model.dimensions,
                engine_model=self.model_handle,
                items=len(inputs),
                cost=budget.model.cost,
            )
        except Exception as failure:
            logger.warning(
                "knowledge_embedding_outcome_unknown class=%s code=%s",
                type(failure).__name__,
                getattr(failure, "code", ""),
            )
            with repo.transaction():
                repo.finish(
                    DispatchResult(
                        dispatch_id=reserved.id,
                        disposition="unknown",
                        diagnostic_code="embedding_outcome_unknown",
                        created_at=repo.now(),
                    ),
                    None,
                )
                current = repo.state(command.id)
                if current.status in ("running", "waiting_engine"):
                    repo.transition(
                        command.id,
                        current.revision,
                        "unknown",
                        diagnostic_code="embedding_outcome_unknown",
                    )
            raise BrokerError("content_provider_unknown") from None
        with repo.transaction():
            repo.finish(
                DispatchResult(
                    dispatch_id=reserved.id,
                    disposition="succeeded",
                    response_sha256=sha(response.raw),
                    actual_tokens=response.usage.total_tokens,
                    actual_cost_minor=response.usage.cost_minor,
                    created_at=repo.now(),
                ),
                response.raw,
            )
            # Retain actual usage first even if rights changed while the provider was executing.
        with repo.transaction():
            self.authority.require(command, budget)
        return response.raw
