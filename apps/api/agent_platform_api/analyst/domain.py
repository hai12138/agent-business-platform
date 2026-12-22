import json
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Annotated, Literal, Protocol, Self
from uuid import UUID

from pydantic import Field, TypeAdapter, ValidationError, field_validator, model_validator

from agent_platform_api.business.domain import Blueprint, Definition
from agent_platform_api.business.errors import ModelingError
from agent_platform_api.business.problems import ModelingProblem, validation_problems
from agent_platform_api.business.proposals import Interview

from .normalization import normalize_response_payload
from .question_sets import QuestionSet, _omit_default


class AnalystError(ModelingError):
    """The modeling conversation did not change any accepted Business fact."""


class AnalystStart(Definition):
    name: str = Field(min_length=1, max_length=160)
    goal: str = Field(min_length=1, max_length=4000)
    channel: Literal["web", "h5"]
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")


class AnalystMessageRequest(Definition):
    expected_conversation_revision: int = Field(ge=1, strict=True)
    expected_business_revision: int = Field(ge=1, strict=True)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")
    text: str = Field(min_length=1, max_length=8000, pattern=r"[^\s]")


class AnalystConversation(Definition):
    id: UUID
    owner_id: UUID
    business_id: UUID
    request: AnalystStart
    request_hash: str = Field(pattern="^[a-f0-9]{64}$")
    revision: int = Field(ge=1)
    status: Literal["active", "archived"] = "active"
    trace_id: UUID
    created_at: datetime
    updated_at: datetime


class AnalystMessage(Definition):
    id: UUID
    conversation_id: UUID
    turn_id: UUID
    owner_id: UUID
    role: Literal["user", "assistant"]
    text: str = Field(min_length=1, max_length=16000, pattern=r"[^\s]")
    created_at: datetime


QuestionText = Annotated[str, Field(min_length=1, max_length=1000, pattern=r"[^\s]")]


class Questions(Definition):
    kind: Literal["questions"] = "questions"
    questions: tuple[QuestionText, ...] = Field(min_length=1, max_length=12)


class ProviderQuestions(Questions):
    """Provider question metadata; the legacy generation type stays unchanged."""

    question_set: QuestionSet | None = Field(
        default=None, exclude_if=lambda value: value is None, json_schema_extra=_omit_default
    )

    @field_validator("question_set", mode="before", json_schema_input_type=QuestionSet)
    @classmethod
    def supplied_question_set(cls, value: object) -> object:
        if value is None:
            raise ValueError("analyst_question_set_invalid")
        return value

    @model_validator(mode="after")
    def exact_question_projection(self) -> Self:
        if self.question_set is not None:
            self.question_set.require_questions(self.questions)
        return self


class StructuredInterview(Definition):
    kind: Literal["interview"] = "interview"
    interview: Interview


AnalystResponse = Annotated[Questions | StructuredInterview, Field(discriminator="kind")]
ProviderAnalystResponse = Annotated[
    ProviderQuestions | StructuredInterview, Field(discriminator="kind")
]


class AnalystContentRejection(Definition):
    """Platform validator verdict on completed model text; carries no model content."""

    kind: Literal["content_rejected"] = "content_rejected"
    code: Literal["invalid_json", "schema", "truncated"]
    problems: tuple[ModelingProblem, ...] = Field(default=(), max_length=20)


AnalystOutcome = Annotated[
    Questions | StructuredInterview | AnalystContentRejection, Field(discriminator="kind")
]

ProviderAnalystOutcome = Annotated[
    ProviderQuestions | StructuredInterview | AnalystContentRejection, Field(discriminator="kind")
]


def parse_analyst_output(text: str) -> Questions | StructuredInterview | AnalystContentRejection:
    """Normalize and validate completed model text into a response or a structural rejection."""
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, RecursionError):
        return AnalystContentRejection(code="invalid_json")
    try:
        return TypeAdapter(AnalystResponse).validate_python(normalize_response_payload(payload))
    except ValidationError as error:
        return AnalystContentRejection(code="schema", problems=validation_problems(error))


def parse_provider_analyst_output(text: str) -> ProviderAnalystOutcome:
    """Validate provider model text; only the platform can create a rejection verdict."""
    try:
        payload = json.loads(text)
    except (json.JSONDecodeError, RecursionError):
        return AnalystContentRejection(code="invalid_json")
    try:
        return TypeAdapter(ProviderAnalystResponse).validate_python(
            normalize_response_payload(payload)
        )
    except ValidationError as error:
        return AnalystContentRejection(code="schema", problems=validation_problems(error))


class AnalystTurnFailure(Definition):
    code: str = Field(min_length=1, max_length=80, pattern=r"^[a-z][a-z0-9_]*$")
    problems: tuple[ModelingProblem, ...] = Field(default=(), max_length=20)


class CatalogRole(Definition):
    resource_id: UUID
    version: str = Field(min_length=1, max_length=200)
    name: str = Field(min_length=1, max_length=200)


class CatalogUnit(Definition):
    id: UUID
    name: str = Field(min_length=1, max_length=200)
    code: str = Field(max_length=200)
    parent_id: UUID | None = None
    leader_user_id: UUID | None = None


class CatalogPerson(Definition):
    id: UUID
    name: str = Field(min_length=1, max_length=200)
    unit_ids: tuple[UUID, ...] = Field(default=(), max_length=50)


class DirectoryCatalog(Definition):
    """Organization units and named enabled people the Analyst may use as handlers."""

    units: tuple[CatalogUnit, ...] = Field(max_length=500)
    people: tuple[CatalogPerson, ...] = Field(max_length=1000)


class ModelingGuidance(Definition):
    version: Literal[
        "analyst-modeling-guidance/1",
        "analyst-modeling-guidance/2",
        "analyst-modeling-guidance/3",
        "analyst-modeling-guidance/4",
        "analyst-modeling-guidance/5",
        "analyst-modeling-guidance/6",
        "analyst-modeling-guidance/7",
        "analyst-modeling-guidance/8",
        "analyst-modeling-guidance/9",
        "analyst-modeling-guidance/10",
    ] = "analyst-modeling-guidance/1"
    rules: tuple[str, ...] = Field(min_length=1, max_length=40)


class AnalystConfirmationRequest(Definition):
    proposal_id: UUID
    expected_conversation_revision: int = Field(ge=1, strict=True)
    expected_business_revision: int = Field(ge=1, strict=True)
    idempotency_key: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$")


class AnalystRevisionRequest(Definition):
    expected_conversation_revision: int = Field(ge=1, strict=True)
    expected_business_revision: int = Field(ge=1, strict=True)


class AnalystRejectionRequest(AnalystRevisionRequest):
    proposal_id: UUID


class AnalystCancellationRequest(Definition):
    expected_conversation_revision: int = Field(ge=1, strict=True)
    expected_turn_revision: int = Field(ge=1, strict=True)


class AnalystArchiveRequest(Definition):
    expected_conversation_revision: int = Field(ge=1, strict=True)


class AnalystBindingRequest(AnalystRevisionRequest):
    requirement_id: UUID
    resource_id: UUID
    resource_version: str = Field(min_length=1, max_length=200)


class AnalystConfirmation(Definition):
    id: UUID
    conversation_id: UUID
    turn_id: UUID
    business_id: UUID
    proposal_id: UUID
    actor_id: UUID
    request: AnalystConfirmationRequest
    request_hash: str = Field(pattern="^[a-f0-9]{64}$")
    business_revision: int = Field(ge=2)
    trace_id: UUID
    created_at: datetime


class AnalystEvent(Definition):
    id: UUID
    conversation_id: UUID
    owner_id: UUID
    turn_id: UUID | None
    revision: int | None
    confirmation_id: UUID | None
    operation: Literal[
        "analyst.created",
        "analyst.accepted",
        "analyst.generating",
        "analyst.questions",
        "analyst.proposal",
        "analyst.confirmed",
        "analyst.cancelled",
        "analyst.failed",
        "analyst.archived",
    ]
    trace_id: UUID
    occurred_at: datetime


class AnalystGenerationContext(Definition):
    """Authoritative draft is separate from untrusted conversational text."""

    pool_kind: Literal["platform_ai"] = "platform_ai"
    task: Literal["business_modeling"] = "business_modeling"
    model_policy_ref: Literal["s5-platform-modeling-test@1"] = "s5-platform-modeling-test@1"
    evidence_kind: Literal["test_adapter"] = "test_adapter"
    business_id: UUID
    business_revision: int = Field(ge=1)
    authoritative_draft: Blueprint
    message: AnalystMessage
    conversation_history: tuple[AnalystMessage, ...] = Field(max_length=100)


class AnalystGenerationJob(Definition):
    id: UUID
    turn_id: UUID
    context_hash: str = Field(pattern="^[a-f0-9]{64}$")
    context: AnalystGenerationContext


class AnalystGenerationResult(Definition):
    job_id: UUID
    turn_id: UUID
    context_hash: str = Field(pattern="^[a-f0-9]{64}$")
    response: AnalystResponse


class AnalystTurn(Definition):
    id: UUID
    conversation_id: UUID
    owner_id: UUID
    business_id: UUID
    request: AnalystMessageRequest
    input_hash: str = Field(pattern="^[a-f0-9]{64}$")
    message_id: UUID
    revision: int = Field(ge=1)
    status: Literal["accepted", "generating", "questions", "proposal", "cancelled", "failed"] = (
        "accepted"
    )
    evidence_kind: Literal["test_adapter"] = "test_adapter"
    job: AnalystGenerationJob | None = None
    questions: tuple[QuestionText, ...] = ()
    proposal_id: UUID | None = None
    result_hash: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    trace_id: UUID
    created_at: datetime
    updated_at: datetime


class PendingAnalystProposal(Definition):
    """Unconfirmed advice, never an authoritative Draft or an execution grant."""

    id: UUID
    business_id: UUID
    base_revision: int = Field(ge=1)
    status: Literal["pending"] = "pending"
    interview: Interview


class ProviderAnalystContext(Definition):
    """Versioned authoritative input; it makes no claim of completed provider evidence."""

    schema_version: Literal["provider-analyst-context/1"] = "provider-analyst-context/1"
    pool_kind: Literal["platform_ai"] = "platform_ai"
    task: Literal["business_modeling"] = "business_modeling"
    business_id: UUID
    business_revision: int = Field(ge=1)
    authoritative_draft: Blueprint
    message: AnalystMessage
    conversation_history: tuple[AnalystMessage, ...] = Field(max_length=100)
    pending_proposal: PendingAnalystProposal | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    # Non-authoritative reference data: binding and confirmation remain Human actions.
    role_catalog: tuple[CatalogRole, ...] | None = Field(
        default=None, max_length=100, exclude_if=lambda value: value is None
    )
    directory_catalog: DirectoryCatalog | None = Field(
        default=None, exclude_if=lambda value: value is None
    )
    modeling_guidance: ModelingGuidance | None = Field(
        default=None, exclude_if=lambda value: value is None
    )

    @model_validator(mode="after")
    def proposal_is_current_advice(self) -> Self:
        if self.pending_proposal is not None and (
            self.pending_proposal.business_id != self.business_id
            or self.pending_proposal.base_revision != self.business_revision
        ):
            raise ValueError("analyst_pending_proposal_conflict")
        return self


class ProviderAnalystJob(Definition):
    id: UUID
    turn_id: UUID
    context_hash: str = Field(pattern="^[a-f0-9]{64}$")
    context: ProviderAnalystContext
    provider_admission_id: UUID
    context_canonical: str = Field(min_length=1, max_length=1048576)

    @model_validator(mode="after")
    def exact_context(self) -> Self:
        import hashlib
        import json

        expected = json.dumps(
            self.context.model_dump(mode="json"),
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        if (
            self.context_canonical != expected
            or self.context_hash != hashlib.sha256(expected.encode()).hexdigest()
        ):
            raise ValueError("analyst_provider_context_conflict")
        return self


class ProviderAnalystReceipt(Definition):
    claim_id: UUID
    evidence_kind: Literal["real_provider", "synthetic_transport"]


class ProviderAnalystResult(Definition):
    job_id: UUID
    turn_id: UUID
    context_hash: str = Field(pattern="^[a-f0-9]{64}$")
    response: ProviderAnalystOutcome | Questions
    receipt: ProviderAnalystReceipt
    output_canonical: str = Field(min_length=1, max_length=327680)
    # The light routing call answered the message itself (a reply, not a question to the person).
    reply: bool = Field(default=False, exclude_if=lambda value: not value)

    @field_validator("response", mode="before")
    @classmethod
    def legacy_question_instance(cls, value: object) -> object:
        if isinstance(value, Questions) and not isinstance(value, ProviderQuestions):
            return value.model_dump(mode="json")
        return value

    @model_validator(mode="after")
    def exact_output(self) -> Self:
        import json

        if self.reply and not (
            isinstance(self.response, Questions) and len(self.response.questions) == 1
        ):
            raise ValueError("analyst_reply_shape_invalid")
        expected = json.dumps(
            {"output": self.response.model_dump(mode="json")},
            sort_keys=True,
            separators=(",", ":"),
            ensure_ascii=False,
            allow_nan=False,
        )
        if self.output_canonical != expected or self.receipt.claim_id != self.job_id:
            raise ValueError("analyst_provider_result_conflict")
        return self


class ProviderAnalystTurn(Definition):
    """Separate strict variant: unchanged legacy rows retain their exact payload/hash."""

    id: UUID
    conversation_id: UUID
    owner_id: UUID
    business_id: UUID
    request: AnalystMessageRequest
    input_hash: str = Field(pattern="^[a-f0-9]{64}$")
    message_id: UUID
    revision: int = Field(ge=2)
    status: Literal["generating", "questions", "proposal", "cancelled", "failed"]
    evidence_kind: Literal["real_provider", "synthetic_transport"] | None = None
    job: ProviderAnalystJob
    questions: tuple[QuestionText, ...] = ()
    proposal_id: UUID | None = None
    result_hash: str | None = Field(default=None, pattern="^[a-f0-9]{64}$")
    trace_id: UUID
    created_at: datetime
    updated_at: datetime
    execution_kind: Literal["provider_execution"] = "provider_execution"
    provider_result: ProviderAnalystResult | None = None
    provider_result_canonical: str | None = Field(default=None, max_length=2097152)
    failure: AnalystTurnFailure | None = Field(default=None, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def exact_evidence(self) -> Self:
        from agent_platform_api.business.version import snapshot_hash

        result = self.provider_result
        if self.failure is not None and self.status != "failed":
            raise ValueError("analyst_provider_evidence_conflict")
        if self.status in ("questions", "proposal"):
            if (
                result is None
                or isinstance(result.response, AnalystContentRejection)
                or result.job_id != self.job.id
                or result.turn_id != self.id
                or result.context_hash != self.job.context_hash
                or self.evidence_kind != result.receipt.evidence_kind
                or self.result_hash != snapshot_hash(result.model_dump(mode="json"))
                or self.provider_result_canonical
                != json.dumps(
                    result.model_dump(mode="json"),
                    sort_keys=True,
                    separators=(",", ":"),
                    ensure_ascii=False,
                    allow_nan=False,
                )
                or (
                    isinstance(result.response, Questions)
                    and (
                        self.status != "questions"
                        or self.questions != result.response.questions
                        or self.proposal_id is not None
                    )
                )
                or (
                    isinstance(result.response, StructuredInterview)
                    and (self.status != "proposal" or self.questions or self.proposal_id is None)
                )
            ):
                raise ValueError("analyst_provider_evidence_conflict")
        elif (
            any(
                value is not None
                for value in (
                    result,
                    self.result_hash,
                    self.evidence_kind,
                    self.proposal_id,
                    self.provider_result_canonical,
                )
            )
            or self.questions
        ):
            raise ValueError("analyst_provider_evidence_unproven")
        return self


StoredAnalystTurn = AnalystTurn | ProviderAnalystTurn


def parse_analyst_turn(payload: object) -> StoredAnalystTurn:
    return TypeAdapter(StoredAnalystTurn).validate_python(payload)


class AnalystRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def get(self, identifier: UUID) -> AnalystConversation: ...
    def for_business(self, business_id: UUID) -> tuple[AnalystConversation, ...]: ...
    def existing(self, owner_id: UUID, key: str) -> AnalystConversation | None: ...
    def create(self, conversation: AnalystConversation) -> None: ...
    def archive(self, conversation: AnalystConversation, expected: int) -> None: ...
    def archive_record(self, conversation_id: UUID) -> AnalystConversation | None: ...
    def turn(self, conversation_id: UUID, identifier: UUID) -> StoredAnalystTurn: ...
    def existing_turn(self, conversation_id: UUID, key: str) -> StoredAnalystTurn | None: ...
    def has_open_turn(self, conversation_id: UUID) -> bool: ...
    def pending(
        self, limit: int = 100, after: UUID | None = None
    ) -> tuple[StoredAnalystTurn, ...]: ...
    def pending_provider(
        self, identifiers: tuple[UUID, ...], limit: int = 100
    ) -> tuple[StoredAnalystTurn, ...]: ...
    def save_turn(
        self, turn: StoredAnalystTurn, expected: int, message: AnalystMessage | None = None
    ) -> None: ...
    def messages(self, conversation_id: UUID) -> tuple[AnalystMessage, ...]: ...
    def context_messages(
        self, conversation_id: UUID, through_message_id: UUID, limit: int = 100
    ) -> tuple[AnalystMessage, ...]: ...
    def confirmation(self, conversation_id: UUID, key: str) -> AnalystConfirmation | None: ...
    def confirm(self, confirmation: AnalystConfirmation) -> None: ...
    def events(self, conversation_id: UUID) -> tuple[AnalystEvent, ...]: ...
