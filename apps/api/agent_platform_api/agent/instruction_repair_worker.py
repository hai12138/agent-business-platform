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
    check_repair,
)
from .output_rules import failure_code, invalid_output

_FAILED = "instruction_repair_failed"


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
            checked = check_repair(output)
            if isinstance(checked, str):
                return self._record(repair, error=invalid_output("instruction_repair", checked))
            return self._record(repair, instruction=checked[0], rationale=checked[1])
        except Exception as error:  # noqa: BLE001 -- finite code only, never provider text
            code = failure_code(error, _FAILED, AgentError)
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
