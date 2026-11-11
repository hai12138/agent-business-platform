"""Trusted instruction-repair worker; at most one provider call per request, no retry."""

from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .errors import AgentError
from .instruction_repair import AgentInstructionRepairs
from .instruction_repair_domain import (
    AgentInstructionRepair,
    AgentInstructionRepairResult,
    validate_repair,
)

_FAILED = "instruction_repair_failed"
_INVALID = "instruction_repair_output_invalid"


class AgentInstructionRepairWorker:
    """Operator composition owns the loop; run accepts only a persisted request ID."""

    def __init__(self, repairs: AgentInstructionRepairs) -> None:
        self.repairs = repairs
        self.repository = repairs.repository

    def run(self, identifier: UUID) -> AgentInstructionRepairResult:
        require_standalone_dispatch()
        repair = self.repository.repair(identifier)
        previous = self.repository.result(identifier)
        if previous is not None:
            return previous
        try:
            if self.repairs.generator is None:
                raise AgentError("instruction_repair_model_unavailable")
            repair = self.repairs.admit(identifier)
            prompt = self.repairs.prompt(repair)
            output = self.repairs.generator.generate(repair, prompt)
            checked = validate_repair(output)
            if checked is None:
                return self._record(repair, error=_INVALID)
            return self._record(repair, instruction=checked[0], rationale=checked[1])
        except Exception as error:  # noqa: BLE001 -- finite code only, never provider text
            code = str(error) if isinstance(error, AgentError) and str(error) else _FAILED
            return self._record(repair, error=code[:120])

    def _record(
        self,
        repair: AgentInstructionRepair,
        *,
        instruction: str | None = None,
        rationale: str | None = None,
        error: str | None = None,
    ) -> AgentInstructionRepairResult:
        with (
            event_context(actor_id=repair.actor_id, actor_kind="human", trace_id=repair.trace_id),
            self.repository.transaction(),
        ):
            result = AgentInstructionRepairResult(
                id=uuid4(),
                repair_id=repair.id,
                repair_hash=repair.integrity_hash,
                instruction=instruction,
                rationale=rationale,
                error_code=error,
                actor_id=repair.actor_id,
                trace_id=repair.trace_id,
                created_at=datetime.now(UTC),
                integrity_hash="0" * 64,
            )
            result = result.model_copy(
                update={"integrity_hash": snapshot_hash(result.model_dump(mode="json"))}
            )
            self.repository.add_result(result)
            return result
