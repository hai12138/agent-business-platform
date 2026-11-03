"""Successful document evidence references; no provider responses or execution authority."""

from uuid import UUID

from agent_platform_api.content.configuration import ExactConfigurationReference as Reference

from .domain import Admission, BrokerError
from .ports import Ledger


def successful_document_evidence(
    repository: Ledger, admission: Admission, lease_id: UUID
) -> tuple[Reference, ...]:
    if (
        admission.profile != "content-embedding-broker/2"
        or admission.context.purpose != "document_embedding"
        or admission.context.command_id is not None
        or admission.issued_at > repository.now()
    ):
        raise BrokerError("content_provider_denied")
    reservations = repository.reservations(admission.id)
    envelopes = {value.digest: value for value in admission.envelopes}
    if (
        not reservations
        or len(reservations) != len(envelopes)
        or {v.envelope_digest for v in reservations} != set(envelopes)
    ):
        raise BrokerError("content_provider_unknown")
    references = []
    tokens = cost = 0
    for value in reservations:
        envelope = envelopes[value.envelope_digest]
        result = repository.completion(value.id)
        if (
            value.admission_id != admission.id
            or value.lease_id != lease_id
            or value.input_bytes != envelope.input_bytes
            or value.max_tokens > envelope.max_tokens
            or not repository.claimed(value.id)
            or result is None
            or result.reservation_id != value.id
            or result.disposition != "succeeded"
            or result.usage is None
            or result.usage.total_tokens > value.max_tokens
            or result.usage.cost_minor > value.max_cost_minor
        ):
            raise BrokerError("content_provider_unknown")
        tokens += result.usage.total_tokens
        cost += result.usage.cost_minor
        references.append(result.reference())
    if tokens > admission.policy.max_tokens or cost > admission.policy.max_cost_minor:
        raise BrokerError("content_provider_budget_exhausted")
    return tuple(references)
