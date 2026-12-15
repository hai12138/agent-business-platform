"""Provider evidence joins the existing owner-bound Analyst lifecycle, never Business facts."""

import json
import re
from datetime import UTC, datetime
from hashlib import sha256
from typing import Protocol
from uuid import UUID, uuid4

from agent_platform_api.business.errors import ModelingError, RevisionConflict
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.provider_boundary import ANALYST_CHAT_ROUTE_EXECUTION_PROFILE
from agent_platform_api.provider_execution.repository import ProviderExecutionRepository

from .domain import (
    AnalystContentRejection,
    AnalystConversation,
    AnalystError,
    AnalystMessage,
    AnalystTurn,
    AnalystTurnFailure,
    DirectoryCatalog,
    ModelingGuidance,
    PendingAnalystProposal,
    ProviderAnalystContext,
    ProviderAnalystJob,
    ProviderAnalystResult,
    ProviderAnalystTurn,
    Questions,
)
from .guidance import ANALYST_GUIDANCE_RULES, ANALYST_GUIDANCE_VERSION
from .service import AnalystService


class AnalystDirectory(Protocol):
    def catalog(self, tenant: UUID | None = None) -> DirectoryCatalog | None: ...


class ProviderAnalystService:
    def __init__(
        self,
        analyst: AnalystService,
        ledger: ProviderExecutionRepository,
        directory: AnalystDirectory | None = None,
    ) -> None:
        self.analyst, self.ledger = analyst, ledger
        self.repository, self.modeling = analyst.repository, analyst.modeling
        dsn = getattr(self.repository, "_dsn", None)
        if directory is None and isinstance(dsn, str):
            from agent_platform_api.persistence.analyst_directory import PostgresAnalystDirectory

            directory = PostgresAnalystDirectory(dsn)
        self.directory = directory

    def context(
        self, conversation: AnalystConversation, turn_id: UUID, *, after_route: bool = False
    ) -> ProviderAnalystContext:
        self.analyst.active(conversation)
        turn = self.repository.turn(conversation.id, turn_id)
        if after_route:
            if not isinstance(turn, ProviderAnalystTurn) or turn.status != "generating":
                raise AnalystError("analyst_turn_not_generating")
        elif not isinstance(turn, AnalystTurn) or turn.status != "accepted":
            raise AnalystError("analyst_turn_not_accepted")
        business = self.modeling.get(conversation.business_id)
        if business.revision != turn.request.expected_business_revision:
            raise RevisionConflict(turn.request.expected_business_revision, business.revision)
        messages = self.repository.context_messages(conversation.id, turn.message_id, 100)
        if not messages or messages[-1].id != turn.message_id:
            raise AnalystError("analyst_message_not_found")
        pending = None
        for message in reversed(messages):
            if message.role != "assistant":
                continue
            prior = self.repository.turn(conversation.id, message.turn_id)
            if prior.status != "proposal" or prior.proposal_id is None:
                continue
            proposal = self.modeling.get_proposal(business.id, prior.proposal_id)
            if (
                proposal.status == "pending"
                and proposal.business_id == business.id
                and proposal.base_revision == business.revision
                and proposal.actor_id == conversation.owner_id
                and proposal.created_at <= turn.created_at
            ):
                pending = PendingAnalystProposal(
                    id=proposal.id,
                    business_id=business.id,
                    base_revision=proposal.base_revision,
                    interview=proposal.interview,
                )
                break
        # Handlers are people, departments and department leaders (Stage B5); no Role catalog.
        return ProviderAnalystContext(
            business_id=business.id,
            business_revision=business.revision,
            authoritative_draft=business.blueprint,
            message=messages[-1],
            conversation_history=messages,
            pending_proposal=pending,
            directory_catalog=(
                self.directory.catalog(self.modeling.repository.business_tenant(business.id))
                if self.directory is not None
                else None
            ),
            modeling_guidance=ModelingGuidance(
                version=ANALYST_GUIDANCE_VERSION, rules=ANALYST_GUIDANCE_RULES
            ),
        )

    def prepare(
        self,
        conversation: AnalystConversation,
        turn_id: UUID,
        admission_id: UUID,
        trace: UUID,
    ) -> ProviderAnalystJob:
        context = self.context(conversation, turn_id)
        digest = snapshot_hash(context.model_dump(mode="json"))
        admission = self.ledger.admission(admission_id)
        if (
            admission is None
            or admission.business_id != conversation.business_id
            or admission.business_revision != context.business_revision
            or admission.approved_context_hash != digest
            or admission.expires_at <= datetime.now(UTC)
            or self.ledger.revoked(admission_id)
        ):
            raise AnalystError("analyst_provider_admission_conflict")
        turn = self.repository.turn(conversation.id, turn_id)
        job = ProviderAnalystJob(
            id=uuid4(),
            turn_id=turn_id,
            context_hash=digest,
            context=context,
            provider_admission_id=admission_id,
            context_canonical=json.dumps(
                context.model_dump(mode="json"),
                sort_keys=True,
                separators=(",", ":"),
                ensure_ascii=False,
            ),
        )
        claimed = ProviderAnalystTurn.model_validate(
            turn.model_dump()
            | {
                "execution_kind": "provider_execution",
                "job": job,
                "provider_result": None,
                "evidence_kind": None,
                "status": "generating",
                "revision": turn.revision + 1,
                "trace_id": trace,
                "updated_at": datetime.now(UTC),
            }
        )
        self.repository.save_turn(claimed, turn.revision)
        return job

    def prepare_analysis(
        self,
        conversation: AnalystConversation,
        turn_id: UUID,
        admission_id: UUID,
        trace: UUID,
    ) -> ProviderAnalystJob:
        """After the routing call said "analyze" (or could not say): the same turn gets its analysis
        job. Only a turn whose current job is a finished routing call may change its job, and the
        context must be byte-for-byte what the routing job carried."""
        turn = self.repository.turn(conversation.id, turn_id)
        if not isinstance(turn, ProviderAnalystTurn) or turn.status != "generating":
            raise AnalystError("analyst_turn_not_generating")
        routed = self.ledger.admission(turn.job.provider_admission_id)
        if (
            routed is None
            or routed.configuration.execution_profile != ANALYST_CHAT_ROUTE_EXECUTION_PROFILE
            or self.ledger.completion(turn.job.id) is None
        ):
            raise AnalystError("analyst_route_not_finished")
        context = self.context(conversation, turn_id, after_route=True)
        digest = snapshot_hash(context.model_dump(mode="json"))
        admission = self.ledger.admission(admission_id)
        if (
            digest != turn.job.context_hash
            or admission is None
            or admission.configuration.execution_profile == ANALYST_CHAT_ROUTE_EXECUTION_PROFILE
            or admission.business_id != conversation.business_id
            or admission.business_revision != context.business_revision
            or admission.approved_context_hash != digest
            or admission.expires_at <= datetime.now(UTC)
            or self.ledger.revoked(admission_id)
        ):
            raise AnalystError("analyst_provider_admission_conflict")
        job = ProviderAnalystJob(
            id=uuid4(),
            turn_id=turn_id,
            context_hash=digest,
            context=context,
            provider_admission_id=admission_id,
            context_canonical=turn.job.context_canonical,
        )
        analysing = ProviderAnalystTurn.model_validate(
            turn.model_dump()
            | {
                "job": job,
                "revision": turn.revision + 1,
                "trace_id": trace,
                "updated_at": datetime.now(UTC),
            }
        )
        self.repository.save_turn(analysing, turn.revision)
        return job

    def complete(
        self,
        conversation: AnalystConversation,
        turn_id: UUID,
        result: ProviderAnalystResult,
        trace: UUID,
    ) -> ProviderAnalystTurn:
        self.analyst.active(conversation)
        result = ProviderAnalystResult.model_validate(result.model_dump())
        turn = self.repository.turn(conversation.id, turn_id)
        if not isinstance(turn, ProviderAnalystTurn) or (
            result.job_id != turn.job.id
            or result.turn_id != turn.id
            or result.context_hash != turn.job.context_hash
        ):
            raise AnalystError("analyst_generation_correlation_conflict")
        digest = snapshot_hash(result.model_dump(mode="json"))
        if turn.status in ("questions", "proposal") and turn.result_hash == digest:
            return turn
        if turn.status != "generating":
            raise AnalystError("analyst_turn_not_generating")
        admission = self.ledger.admission(turn.job.provider_admission_id)
        claim = self.ledger.claim(result.receipt.claim_id)
        receipt = self.ledger.completion(result.receipt.claim_id)
        if (
            admission is None
            or claim is None
            or receipt is None
            or claim.id != turn.job.id
            or claim.source_id != turn.job.id
            or claim.source != "analyst_job"
            or claim.admission_id != admission.id
            or claim.owner_id != admission.owner_id
            or (claim.requested_by or claim.owner_id) != turn.owner_id
            or claim.business_id != turn.business_id
            or admission.business_id != turn.business_id
            or admission.business_revision != turn.request.expected_business_revision
            or admission.approved_context_hash != turn.job.context_hash
            or claim.context_hash != turn.job.context_hash
            or claim.evidence_hash
            != snapshot_hash(admission.configuration.evidence.model_dump(mode="json"))
            or receipt.status != "passed"
            or receipt.evidence_kind != result.receipt.evidence_kind
            or receipt.output_hash != sha256(result.output_canonical.encode()).hexdigest()
        ):
            raise AnalystError("analyst_provider_receipt_conflict")
        if result.reply != (
            admission.configuration.execution_profile == ANALYST_CHAT_ROUTE_EXECUTION_PROFILE
        ):
            raise AnalystError("analyst_provider_receipt_conflict")
        business = self.modeling.get(conversation.business_id)
        if business.revision != turn.request.expected_business_revision:
            raise RevisionConflict(turn.request.expected_business_revision, business.revision)
        if isinstance(result.response, AnalystContentRejection):
            # The completed, metered output failed the platform validator; only its
            # structural problems are retained for the Human and the next Turn.
            return self.fail(
                conversation,
                turn_id,
                turn.job,
                trace,
                AnalystTurnFailure(
                    code="analyst_output_" + result.response.code,
                    problems=result.response.problems,
                ),
            )
        if isinstance(result.response, Questions):
            questions, proposal_id, text = (
                result.response.questions,
                None,
                "\n".join(result.response.questions),
            )
        else:
            try:
                proposal = self.modeling.propose(
                    business.id,
                    business.revision,
                    result.response.interview,
                    actor_id=conversation.owner_id,
                    trace_id=trace,
                    normalize=True,
                )
            except RevisionConflict:
                raise
            except ModelingError as error:
                # Domain rules rejected this exact output before storing a Proposal.
                # The passed provider receipt remains accurate and intact.
                code = str(error) if _CODE.fullmatch(str(error)) else "invalid_proposal"
                return self.fail(
                    conversation,
                    turn_id,
                    turn.job,
                    trace,
                    AnalystTurnFailure(code=code, problems=error.problems[:20]),
                )
            questions, proposal_id, text = (), proposal.id, result.response.interview.statement
        now = datetime.now(UTC)
        completed = ProviderAnalystTurn.model_validate(
            turn.model_dump()
            | {
                "status": "questions" if proposal_id is None else "proposal",
                "questions": questions,
                "proposal_id": proposal_id,
                "result_hash": digest,
                "provider_result": result,
                "provider_result_canonical": json.dumps(
                    result.model_dump(mode="json"),
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                ),
                "evidence_kind": receipt.evidence_kind,
                "revision": turn.revision + 1,
                "trace_id": trace,
                "updated_at": now,
            }
        )
        self.repository.save_turn(
            completed,
            turn.revision,
            AnalystMessage(
                id=uuid4(),
                conversation_id=conversation.id,
                turn_id=turn.id,
                owner_id=turn.owner_id,
                role="assistant",
                text=text,
                created_at=now,
            ),
        )
        return completed

    def fail(
        self,
        conversation: AnalystConversation,
        turn_id: UUID,
        job: ProviderAnalystJob,
        trace: UUID,
        failure: AnalystTurnFailure | None = None,
    ) -> ProviderAnalystTurn:
        job = ProviderAnalystJob.model_validate(job.model_dump())
        turn = self.repository.turn(conversation.id, turn_id)
        if not isinstance(turn, ProviderAnalystTurn) or turn.job != job:
            raise AnalystError("analyst_generation_correlation_conflict")
        if turn.status != "generating":
            return turn
        now = datetime.now(UTC)
        failed = ProviderAnalystTurn.model_validate(
            turn.model_dump()
            | {
                "status": "failed",
                "revision": turn.revision + 1,
                "trace_id": trace,
                "updated_at": now,
                "failure": failure,
            }
        )
        message = (
            None
            if failure is None
            else AnalystMessage(
                id=uuid4(),
                conversation_id=conversation.id,
                turn_id=turn.id,
                owner_id=turn.owner_id,
                role="assistant",
                text=failure_text(failure),
                created_at=now,
            )
        )
        self.repository.save_turn(failed, turn.revision, message)
        return failed


_CODE = re.compile(r"^[a-z][a-z0-9_]{0,79}$")


def failure_text(failure: AnalystTurnFailure) -> str:
    """Human-visible and next-Turn feedback; platform paths and rule text only."""
    if failure.code == "analyst_output_truncated":
        # CR-DEMO-19 C: the output bound was reached; no model text is retained or shown.
        return (
            "本轮输出超过长度上限，未产生提案（analyst_output_truncated）。"
            "请简化业务描述，或分步说明（例如先说明主流程和角色，再补充提醒、异常和字段），以开始新一轮。"
        )
    lines = [f"本轮生成未通过平台校验（{failure.code}），未产生提案。需要修正的问题："]
    lines += [
        f"- {problem.path or '(root)'}: {problem.message} [{problem.type}]"
        for problem in failure.problems
    ]
    if not failure.problems:
        lines.append("- (no structural detail)")
    lines.append("请回复「按以上问题修正后重新生成」或补充说明，以开始新一轮。")
    return "\n".join(lines)[:16000]
