"""Bounded signed-event transport. Current authorization belongs to the receipt service."""

import hashlib
import hmac
import json
import re
from typing import TypeVar
from uuid import UUID

from pydantic import JsonValue, ValidationError

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.capability.callback_types import CallbackEvent, CandidateTestEvent
from agent_platform_api.capability.contracts import (
    CapabilityContract,
    CapabilityReference,
    ProviderReference,
)
from agent_platform_api.capability.errors import CapabilityConflict
from agent_platform_api.capability.provider import ProviderRequest, ProviderResult
from agent_platform_api.capability.schema import validate_payload

from .configuration import CallbackBinding
from .credentials import CredentialPort, CredentialUnavailable

EventEnvelope = TypeVar("EventEnvelope", CallbackEvent, CandidateTestEvent)


class EventProvider:
    """A configured inbound subscription has no synthetic external completion effect."""

    def __init__(self, binding: CallbackBinding, credentials: CredentialPort) -> None:
        self.binding, self.credentials = binding, credentials

    def execute(self, contract: CapabilityContract, request: ProviderRequest) -> ProviderResult:
        binding = self.binding
        reference = ProviderReference(
            source_id=binding.source_id, binding_id=binding.id, revision=binding.revision
        )
        if (
            contract.kind != "Event"
            or contract.provider != reference
            or contract.environment != binding.environment
            or binding.environment != "TEST"
            or not binding.enabled
        ):
            raise CapabilityConflict("event_binding_mismatch")
        material = self.credentials.resolve(binding.signing_credential_ref, binding.environment)
        if not material.callback_secret:
            raise CredentialUnavailable()
        validate_payload(contract.input_schema, request.input)
        return ProviderResult(outcome="pending", code="subscription_waiting")


def _unique_object(pairs: list[tuple[str, JsonValue]]) -> dict[str, JsonValue]:
    result: dict[str, JsonValue] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate event field")
        result[key] = value
    return result


class CallbackVerifier:
    def __init__(self, binding: CallbackBinding, credentials: CredentialPort) -> None:
        self.binding, self.credentials = binding, credentials

    @property
    def service_identity_id(self) -> UUID:
        return self.binding.service_identity_id

    def verify(
        self,
        *,
        reference: CapabilityReference,
        contract: CapabilityContract,
        body: bytes,
        timestamp: str,
        signature: str,
        actor: Subject,
        now_epoch: int,
    ) -> CallbackEvent:
        if actor.kind != SubjectKind.SERVICE or actor.id != self.binding.service_identity_id:
            raise CapabilityConflict("invalid_callback")
        return self._verify_envelope(
            reference=reference,
            contract=contract,
            body=body,
            timestamp=timestamp,
            signature=signature,
            now_epoch=now_epoch,
            event_type=CallbackEvent,
        )

    def verify_test(
        self,
        *,
        run_id: UUID,
        reference: CapabilityReference,
        contract: CapabilityContract,
        body: bytes,
        timestamp: str,
        signature: str,
        now_epoch: int,
    ) -> CandidateTestEvent:
        """Manual human-governed specimen; not an authenticated runtime sender operation."""
        event = self._verify_envelope(
            reference=reference,
            contract=contract,
            body=body,
            timestamp=timestamp,
            signature=signature,
            now_epoch=now_epoch,
            event_type=CandidateTestEvent,
        )
        if event.test_run_id != run_id:
            raise CapabilityConflict("test_event_correlation_mismatch")
        return event

    def _verify_envelope(
        self,
        *,
        reference: CapabilityReference,
        contract: CapabilityContract,
        body: bytes,
        timestamp: str,
        signature: str,
        now_epoch: int,
        event_type: type[EventEnvelope],
    ) -> EventEnvelope:
        binding = self.binding
        event_contract = contract.event
        if (
            not binding.enabled
            or binding.environment != "TEST"
            or contract.environment != binding.environment
            or event_contract is None
            or len(body) > 1_048_576
            or not body
            or re.fullmatch(r"[0-9]{10,12}", timestamp) is None
            or re.fullmatch(r"[a-f0-9]{64}", signature) is None
        ):
            raise CapabilityConflict("invalid_callback")
        age = now_epoch - int(timestamp)
        if age < 0 or age > event_contract.freshness_seconds:
            raise CapabilityConflict("callback_not_fresh")
        try:
            material = self.credentials.resolve(binding.signing_credential_ref, binding.environment)
        except CredentialUnavailable:
            raise CapabilityConflict("callback_credential_unavailable") from None
        if not material.callback_secret:
            raise CapabilityConflict("callback_credential_unavailable")
        expected = hmac.new(
            material.callback_secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(expected, signature):
            raise CapabilityConflict("invalid_callback_signature")
        try:
            event = event_type.model_validate(json.loads(body, object_pairs_hook=_unique_object))
        except (ValueError, ValidationError, RecursionError):
            raise CapabilityConflict("invalid_callback") from None
        expected_provider = ProviderReference(
            source_id=binding.source_id, binding_id=binding.id, revision=binding.revision
        )
        declared = event_contract.callback_provider
        if declared is None and contract.kind == "Event":
            declared = contract.provider
        if (
            event.provider != expected_provider
            or event.provider != declared
            or event.capability != reference
            or event.environment != contract.environment
            or event.name != event_contract.name
        ):
            raise CapabilityConflict("callback_correlation_mismatch")
        validate_payload(contract.output_schema, event.output)
        return event
