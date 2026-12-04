"""Trusted routing-case generation worker; at most one provider call per request, no retry."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .errors import AgentError
from .output_rules import failure_code, invalid_output
from .routing_case_domain import (
    AgentRoutingCaseGeneration,
    AgentRoutingCaseGenerationResult,
    GeneratedPositive,
    check_generated,
)
from .routing_case_generation import AgentRoutingCaseGenerations

_FAILED = "routing_case_generation_failed"


class AgentRoutingCaseGenerationWorker:
    """Operator composition owns the loop; run accepts only a persisted request ID."""

    def __init__(self, generations: AgentRoutingCaseGenerations) -> None:
        self.generations = generations
        self.repository = generations.repository

    def run(self, identifier: UUID) -> AgentRoutingCaseGenerationResult:
        require_standalone_dispatch()
        generation = self.repository.generation(identifier)
        previous = self.repository.result(identifier)
        if previous is not None:
            return previous
        try:
            if self.generations.generator is None:
                raise AgentError("routing_case_generation_model_unavailable")
            generation = self.generations.admit(identifier)
            prompt = self.generations.prompt(generation)
            output = self.generations.generator.generate(generation, prompt)
            checked = check_generated(
                output,
                generation.capabilities,
                generation.positives_per_capability,
                generation.negative_count,
                generation.data_qa_models,
            )
            if isinstance(checked, str):
                return self._record(
                    generation, error=invalid_output("routing_case_generation", checked)
                )
            positives: tuple[GeneratedPositive, ...] = checked[0]
            return self._record(generation, positives=positives, negatives=checked[1])
        except Exception as error:  # noqa: BLE001 -- finite code only, never provider text
            code = failure_code(error, _FAILED, AgentError)
            return self._record(generation, error=code[:120])

    def _record(
        self,
        generation: AgentRoutingCaseGeneration,
        *,
        positives: tuple[GeneratedPositive, ...] = (),
        negatives: tuple[str, ...] = (),
        error: str | None = None,
    ) -> AgentRoutingCaseGenerationResult:
        with (
            event_context(
                actor_id=generation.actor_id, actor_kind="human", trace_id=generation.trace_id
            ),
            self.repository.transaction(),
        ):
            result = AgentRoutingCaseGenerationResult(
                id=uuid4(),
                generation_id=generation.id,
                generation_hash=generation.integrity_hash,
                positives=positives,
                negatives=negatives,
                error_code=error,
                actor_id=generation.actor_id,
                trace_id=generation.trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            result = result.model_copy(
                update={"integrity_hash": snapshot_hash(result.model_dump(mode="json"))}
            )
            self.repository.add_result(result)
            return result
