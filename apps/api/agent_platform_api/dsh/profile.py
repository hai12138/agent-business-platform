"""Reviewed Gateway artifacts only; callers cannot supply runtime versions or hashes."""

from enum import Enum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, JsonValue

from agent_platform_api.capability.models import ContractModel


class DshGatewayProfile(Enum):
    CONFORMANCE = "1.0.0"
    PLATFORM_FORWARDING = "1.1.0"
    PLATFORM_FORWARDING_LINUX = "1.1.0-linux-x64"

    @property
    def forwarding(self) -> bool:
        return self in (self.PLATFORM_FORWARDING, self.PLATFORM_FORWARDING_LINUX)

    @property
    def gateway_version(self) -> str:
        return "1.1.0" if self.forwarding else "1.0.0"

    @property
    def payload_sha256(self) -> str | None:
        if self is self.PLATFORM_FORWARDING_LINUX:
            return LINUX_FORWARDING_PAYLOAD_SHA256
        return FORWARDING_PAYLOAD_SHA256 if self.forwarding else None


FORWARDING_PAYLOAD_SHA256 = "fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05"
LINUX_FORWARDING_PAYLOAD_SHA256 = "e12d9dba1c8c28c2fe27a88defbb13383845a4946cf0625af304904d6224f672"

type ForwardingPayload = Literal[
    "fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05",
    "e12d9dba1c8c28c2fe27a88defbb13383845a4946cf0625af304904d6224f672",
]


def forwarding_payload(profile: DshGatewayProfile) -> ForwardingPayload:
    """Closed persisted identity of an admitted forwarding target."""
    if profile is DshGatewayProfile.PLATFORM_FORWARDING:
        return "fd1dab0ecf95de844cab0b2b474a2fba14d8653ca311e070fb02d32183404c05"
    if profile is DshGatewayProfile.PLATFORM_FORWARDING_LINUX:
        return "e12d9dba1c8c28c2fe27a88defbb13383845a4946cf0625af304904d6224f672"
    raise ValueError("forwarding_gateway_profile_required")

type UuidReference = Annotated[
    str,
    Field(pattern=r"(?i)^[0-9a-f]{8}-[0-9a-f]{4}-[1-5][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"),
]


class _ForwardingInput(ContractModel):
    invocation_ref: UuidReference


def require_forwarding_input(value: dict[str, JsonValue]) -> None:
    _ForwardingInput.model_validate(value)


class _QueryResult(ContractModel):
    kind: Literal["query"]
    data: dict[str, JsonValue]


class _ActionReceipt(ContractModel):
    kind: Literal["action"]
    command_ref: UuidReference
    state: Literal["pending", "dispatching", "succeeded", "failed", "outcome_unknown"]


class _ForwardingReceipt(ContractModel):
    contract: Literal["platform-agent-invocation/1"]
    invocation_ref: UuidReference
    execution_id: UuidReference
    trace_id: UuidReference
    mode: Literal["query", "action"]
    result_ref: UuidReference
    result: Annotated[_QueryResult | _ActionReceipt, Field(discriminator="kind")]


def require_forwarding_receipt(
    value: JsonValue,
    *,
    invocation_ref: JsonValue,
    execution_id: UUID,
    trace_id: UUID,
    mode: Literal["query", "action"],
) -> None:
    """Validate a correlated transport receipt, never infer Business completion from it."""
    receipt = _ForwardingReceipt.model_validate(value)
    if (
        receipt.invocation_ref != invocation_ref
        or receipt.execution_id != str(execution_id)
        or receipt.trace_id != str(trace_id)
        or receipt.mode != mode
        or receipt.result.kind != mode
    ):
        raise ValueError("forwarding_receipt_mismatch")
