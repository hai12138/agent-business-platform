"""Explicit trusted turn admissions; no HTTP execution, fallback or automatic retry."""

import json
from collections.abc import Callable, Mapping
from typing import Literal
from uuid import UUID

from pydantic import TypeAdapter

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import require_standalone_dispatch
from agent_platform_api.provider_execution.domain import ProviderResultRejected
from agent_platform_api.provider_execution.service import ProviderExecutionService

from .domain import (
    AnalystError,
    ProviderAnalystOutcome,
    ProviderAnalystReceipt,
    ProviderAnalystResult,
    ProviderAnalystTurn,
    StoredAnalystTurn,
)
from .execution_status import execution_status
from .provider_service import ProviderAnalystService
from .worker import AnalystWorkerAuthority


class ProviderAnalystWorker(AnalystWorkerAuthority):
    def __init__(
        self,
        service: ProviderAnalystService,
        access: AccessApplication,
        provider: ProviderExecutionService,
        *,
        admissions: Mapping[UUID, UUID],
        eligibility: Callable[[UUID, UUID], bool] | None = None,
    ) -> None:
        super().__init__(
            service.analyst,
            access.repository,
            access.directory,
            access.authorization,
            environment=access.environment,
        )
        self.provider_service, self.provider = service, provider
        if len(admissions) > 100:
            raise AnalystError("analyst_invalid_delivery_limit")
        self.admissions = dict(admissions)
        self.eligibility = eligibility

    def run_once(self, limit: int = 100) -> tuple[StoredAnalystTurn, ...]:
        require_standalone_dispatch()
        return tuple(
            self.run(turn.conversation_id, turn.id)
            for turn in self.service.repository.pending_provider(tuple(self.admissions), limit)
        )

    def run(
        self,
        conversation_id: UUID,
        turn_id: UUID,
        *,
        phase: Literal["analysis", "route", "analysis_after_route"] = "analysis",
    ) -> StoredAnalystTurn:
        """`route`: the light routing call. A reply completes the turn; anything else (an "analyze"
        verdict, an unreadable answer, or a provider failure after the claim was made) returns the
        still-generating turn so the analysis can follow. `analysis_after_route` gives that turn its
        analysis job first. A refusal, a stop or lost authority raises, as for any call."""
        require_standalone_dispatch()
        admission_id = self.admissions.get(turn_id)
        if admission_id is None or admission_id not in self.provider.admitted_ids:
            raise AnalystError("analyst_provider_unconfigured")

        def eligible() -> bool:
            return self.eligibility is None or self.eligibility(turn_id, admission_id)

        if not eligible():
            raise ProviderResultRejected("provider_selection_unavailable")
        repository = self.service.repository
        try:
            with self.access_repository.transaction():
                conversation = repository.get(conversation_id)
                turn = repository.turn(conversation_id, turn_id)
                subject = self._require(conversation, turn)
                with event_context(actor_id=subject.id, actor_kind="human", trace_id=turn.trace_id):
                    if phase == "analysis_after_route":
                        job = self.provider_service.prepare_analysis(
                            conversation, turn_id, admission_id, turn.trace_id
                        )
                    else:
                        job = self.provider_service.prepare(
                            conversation, turn_id, admission_id, turn.trace_id
                        )
            try:
                outcome = self.provider.execute(
                    admission_id,
                    "analyst_job",
                    job.id,
                    job.context.model_dump(mode="json"),
                    subject=subject,
                    trace=turn.trace_id,
                    business_id=turn.business_id,
                    eligibility=eligible,
                )
                if phase == "route" and outcome.output == {"kind": "analyze"}:
                    with self.access_repository.transaction():
                        return repository.turn(conversation_id, turn_id)
                response: ProviderAnalystOutcome = TypeAdapter(
                    ProviderAnalystOutcome
                ).validate_python(outcome.output)
                if outcome.receipt.evidence_kind is None:
                    raise AnalystError("analyst_provider_receipt_conflict")
                result = ProviderAnalystResult(
                    job_id=job.id,
                    turn_id=turn_id,
                    context_hash=job.context_hash,
                    response=response,
                    receipt=ProviderAnalystReceipt(
                        claim_id=outcome.receipt.claim_id,
                        evidence_kind=outcome.receipt.evidence_kind,
                    ),
                    output_canonical=json.dumps(
                        {"output": response.model_dump(mode="json")},
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                    ),
                    reply=phase == "route",
                )
            except (ProviderResultRejected, AccessDeniedError):
                # Actual accounting survives; lost current authority is not a model failure.
                raise
            except Exception:
                if phase == "route":
                    # Fail-safe: a routing call that ran (or timed out) and could not answer never
                    # blocks the analysis. Nothing in the ledger (a refusal before the call) is a
                    # refusal like any other and is handled below.
                    try:
                        with self.access_repository.transaction():
                            if self.provider.repository.completion(job.id) is not None:
                                return repository.turn(conversation_id, turn_id)
                    except Exception:  # noqa: BLE001 - unreadable receipt: do not guess
                        raise ProviderResultRejected("provider_result_unavailable") from None
                # A terminal unknown ledger receipt is not a proved failed model
                # generation. Retain the cancellable Turn and never redispatch it.
                try:
                    with self.access_repository.transaction():
                        receipt = self.provider.repository.completion(job.id)
                        unknown = receipt is not None and receipt.status == "unknown"
                        if unknown:
                            retained = repository.turn(conversation_id, turn_id)
                            if not isinstance(retained, ProviderAnalystTurn) or retained.job != job:
                                raise AnalystError("analyst_generation_correlation_conflict")
                            if (
                                execution_status(retained, self.provider.repository).execution_state
                                != "unknown"
                            ):
                                raise AnalystError("analyst_provider_receipt_conflict")
                except Exception:
                    # An unreadable/mismatched receipt is not proof of failure either.
                    raise ProviderResultRejected("provider_result_unavailable") from None
                if unknown:
                    raise ProviderResultRejected("provider_call_unknown") from None
                try:
                    with self.access_repository.transaction():
                        current = repository.get(conversation_id)
                        current_turn = repository.turn(conversation_id, turn_id)
                        with event_context(
                            actor_id=current.owner_id,
                            actor_kind="human",
                            trace_id=current_turn.trace_id,
                        ):
                            self.provider_service.fail(current, turn_id, job, current_turn.trace_id)
                except Exception:
                    raise AnalystError("analyst_generation_failed") from None
                raise AnalystError("analyst_generation_failed") from None
            with self.access_repository.transaction():
                current = repository.get(conversation_id)
                current_turn = repository.turn(conversation_id, turn_id)
                subject = self._require(current, current_turn)
                with event_context(
                    actor_id=subject.id, actor_kind="human", trace_id=current_turn.trace_id
                ):
                    if not eligible():
                        raise ProviderResultRejected("provider_selection_unavailable")
                    self.provider.require_current_result(job.id, subject, current_turn.trace_id)
                    return self.provider_service.complete(
                        current, turn_id, result, current_turn.trace_id
                    )
        except AccessDeniedError as error:
            if error.decision is not None:
                self.access_repository.append_audit(error.decision)
            raise
