"""Closed projection of legacy processing control facts; never execution admission."""

from typing import Literal
from uuid import UUID

from pydantic import AwareDatetime, Field

from .processing import Closed, Status


class RegisterProcessing(Closed):
    idempotency_key: UUID


class CancelProcessing(RegisterProcessing):
    expected_revision: int = Field(ge=1, strict=True)


class ProcessingView(Closed):
    asset_id: UUID
    intent_id: UUID
    generation_id: UUID
    source_revision: int = Field(ge=1, strict=True)
    state_revision: int = Field(ge=1, strict=True)
    state: Status
    attempt: int = Field(ge=0, strict=True)
    cancel_requested: bool
    source_matches_current: bool
    execution_allowed: Literal[False] = False
    evidence_origin: Literal["platform_journal"] = "platform_journal"


class CancellationReceipt(Closed):
    idempotency_key: UUID
    action: Literal["cancel"] = "cancel"
    event_id: UUID
    created_at: AwareDatetime
    accepted: ProcessingView
    current: ProcessingView
