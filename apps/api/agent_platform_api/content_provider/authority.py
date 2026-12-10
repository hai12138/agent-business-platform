"""Requester credential authority plus a separately qualified current content port."""

from uuid import UUID

from pydantic import SecretStr

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.events.context import event_context
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.provider_boundary import embedding_operation_endpoint

from .domain import Admission, BrokerError
from .ports import CurrentAuthority, Phase


class CredentialOwnerAuthority:
    def __init__(self, credentials: ModelCredentialService, content: CurrentAuthority) -> None:
        self.credentials, self.content = credentials, content

    def require(
        self, admission: Admission, subject: Subject, trace_id: UUID, *, phase: Phase
    ) -> None:
        self.content.require(admission, subject, trace_id, phase=phase)
        with event_context(actor_id=subject.id, actor_kind="human", trace_id=trace_id):
            binding = self.credentials.use_binding(
                admission.model.id,
                admission.model.revision,
                admission.credential_generation,
                subject,
                trace_id,
            )
        if (
            binding.provider,
            binding.model_id,
            embedding_operation_endpoint(binding.endpoint),
        ) != (admission.provider, admission.upstream_model, admission.endpoint):
            raise BrokerError("content_provider_denied")


class PlatformSecretResolver:
    def __init__(self, credentials: ModelCredentialService) -> None:
        self.credentials = credentials

    def resolve(self, admission: Admission, subject: Subject, trace_id: UUID) -> SecretStr:
        with event_context(actor_id=subject.id, actor_kind="human", trace_id=trace_id):
            return self.credentials.resolve_for_use(
                admission.model.id,
                admission.model.revision,
                admission.credential_generation,
                subject,
                trace_id,
            )
