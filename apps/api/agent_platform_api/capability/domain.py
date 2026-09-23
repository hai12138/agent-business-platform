from datetime import datetime
from enum import StrEnum
from uuid import UUID

from pydantic import Field

from .contracts import CapabilityContract
from .models import ContractModel


class CapabilityKind(StrEnum):
    QUERY = "Query"
    ACTION = "Action"
    EVENT = "Event"


class CapabilityState(StrEnum):
    DETECTED = "Detected"
    CANDIDATE = "Candidate"
    REVIEW = "Review"
    TEST = "Test"
    PUBLISHED = "Published"
    DISABLED = "Disabled"
    DEPRECATED = "Deprecated"


class TestEvidence(ContractModel):
    passed: bool
    code: str
    evidence_ref: str
    contract_digest: str
    tested_at: datetime


class Capability(ContractModel):
    id: UUID
    version: int = Field(ge=1)
    revision: int = Field(ge=1)
    name: str = Field(min_length=1, max_length=160, pattern=r"^[^\x00]+$")
    kind: CapabilityKind
    source_id: UUID
    state: CapabilityState
    created_at: datetime
    updated_at: datetime
    contract: CapabilityContract | None = None
    contract_digest: str | None = None
    test_evidence: TestEvidence | None = None
    published_at: datetime | None = None

    @property
    def invocable(self) -> bool:
        return self.state in (CapabilityState.PUBLISHED, CapabilityState.DEPRECATED)


class CapabilityEvent(ContractModel):
    id: UUID
    capability_id: UUID
    version: int
    operation: str
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime
