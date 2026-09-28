from typing import Protocol

from pydantic import TypeAdapter

from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.connection import require_standalone_dispatch

from .domain import (
    AnalystError,
    AnalystGenerationJob,
    AnalystGenerationResult,
    AnalystResponse,
)
from .domain import AnalystGenerationContext as AnalystGenerationContext


class AnalystModelPort(Protocol):
    def analyze(self, context: AnalystGenerationContext) -> AnalystResponse: ...


class AnalystModelRunner:
    """Model transport only: no authority, credentials, repositories or S2 mutations."""

    def generate(
        self, job: AnalystGenerationJob, model: AnalystModelPort
    ) -> AnalystGenerationResult:
        require_standalone_dispatch()
        job = AnalystGenerationJob.model_validate(job.model_dump())
        if snapshot_hash(job.context.model_dump(mode="json")) != job.context_hash:
            raise AnalystError("analyst_context_integrity_conflict")
        response = model.analyze(job.context)
        return AnalystGenerationResult(
            job_id=job.id,
            turn_id=job.turn_id,
            context_hash=job.context_hash,
            response=TypeAdapter(AnalystResponse).validate_python(response.model_dump()),
        )
