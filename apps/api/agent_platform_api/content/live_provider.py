"""A–E/F exact ledger bridge. This reader cannot issue policy, admission or model authority."""

from typing import Protocol
from uuid import UUID

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content_provider.domain import Admission, WorkloadContext, sha
from agent_platform_api.content_provider.service import ContentProviderBroker

from .configuration import ConfiguredGeneration
from .domain import ContentError
from .live_domain import LiveOperation, LiveQualification
from .processing import ProcessingState


def document_context(
    generation: ConfiguredGeneration, parent: ProcessingState | LiveOperation, actor: Subject
) -> WorkloadContext:
    """Use the immutable dispatch parent, including its original claim revision."""
    return WorkloadContext(
        actor_id=actor.id,
        asset_id=generation.asset_id,
        source_revision=generation.source_revision,
        generation_id=generation.id,
        source_digest=generation.source_digest,
        configuration_digest=generation.configuration_digest,
        purpose="document_embedding",
        target_id=parent.intent_id if isinstance(parent, ProcessingState) else parent.target_id,
        state_revision=parent.state_revision,
        attempt_id=parent.attempt_id,
        fence=parent.fence,
    )


def query_context(
    generation: ConfiguredGeneration, command_id: UUID, actor: Subject
) -> WorkloadContext:
    return WorkloadContext(
        actor_id=actor.id,
        asset_id=generation.asset_id,
        source_revision=generation.source_revision,
        generation_id=generation.id,
        source_digest=generation.source_digest,
        configuration_digest=generation.configuration_digest,
        purpose="query_embedding",
        command_id=command_id,
    )


def _saved_endpoint(operation: str) -> str:
    """The saved root an admission's `.../embeddings` URL was derived from."""
    suffix = "/embeddings"
    return operation[: -len(suffix)] if operation.endswith(suffix) else operation


class LiveProviderGuard(Protocol):
    query_supported: bool

    def require(
        self,
        context: WorkloadContext,
        generation: ConfiguredGeneration,
        qualification: LiveQualification,
        actor: Subject,
        trace: UUID,
        *,
        completed: bool = False,
    ) -> str:
        """Return the current command handle; completion requires real ledger rows."""
        ...


class UnavailableLiveProvider:
    query_supported = False

    def require(
        self,
        context: WorkloadContext,
        generation: ConfiguredGeneration,
        qualification: LiveQualification,
        actor: Subject,
        trace: UUID,
        *,
        completed: bool = False,
    ) -> str:
        raise ContentError("content_provider_execution_unavailable")


class BrokerExecutionGuard:
    """Read the committed F admission and compare every shared A–E identity before use.

    Current authority remains the broker's responsibility. Its default unavailable source is
    never replaced here. No HTTP payload, file, reference value or engine DONE issues evidence.
    """

    # Selected rc2 public retrieval uses the dataset model, with no per-query handle.
    query_supported = False

    def __init__(self, broker: ContentProviderBroker) -> None:
        self.broker = broker

    @staticmethod
    def _match(
        admission: Admission,
        context: WorkloadContext,
        generation: ConfiguredGeneration,
        qualification: LiveQualification,
        actor: Subject,
    ) -> None:
        material, model = qualification.material, qualification.material.embedding
        if (
            actor.kind is not SubjectKind.HUMAN
            or context.actor_id != actor.id
            or qualification.actor_id != actor.id
            or admission.context != context
            or (
                context.asset_id,
                context.source_revision,
                context.generation_id,
                context.source_digest,
                context.configuration_digest,
            )
            != (
                generation.asset_id,
                generation.source_revision,
                generation.id,
                generation.source_digest,
                generation.configuration_digest,
            )
            or (
                material.asset_id,
                material.source_revision,
                material.generation_id,
                material.source_digest,
                material.configuration_digest,
            )
            != (
                generation.asset_id,
                generation.source_revision,
                generation.id,
                generation.source_digest,
                generation.configuration_digest,
            )
            or admission.model != model.model
            or admission.provider != model.provider
            or admission.upstream_model != model.model_id
            or model.endpoint_digest
            not in (
                sha(admission.endpoint.encode("utf-8")),
                sha(_saved_endpoint(admission.endpoint).encode("utf-8")),
            )
            or admission.dimensions != model.dimensions
            or admission.credential != model.credential
            or admission.credential_generation != model.credential_generation
            or admission.model_qualification != model.qualification
            or admission.policy.reference() != model.budget
            or admission.provider_egress != model.egress
            or admission.engine_egress != material.egress
            or admission.engine_artifact != material.profile.reference()
            or {(s.id, s.sha256) for s in admission.sources}
            != {(s.file_id, s.sha256) for s in generation.sources}
            or len(admission.sources) != len({s.file_id for s in generation.sources})
        ):
            raise ContentError("content_provider_evidence_mismatch")

    def require(
        self,
        context: WorkloadContext,
        generation: ConfiguredGeneration,
        qualification: LiveQualification,
        actor: Subject,
        trace: UUID,
        *,
        completed: bool = False,
    ) -> str:
        if context.purpose == "query_embedding":
            raise ContentError("rc2_query_workload_isolation_unavailable")
        # One local transaction keeps current receipt/readback decisions together. This path
        # never resolves a credential, issues a lease, reserves spending or sends a request.
        with self.broker.repository.transaction():
            value = self.broker.current(context, subject=actor, trace_id=trace)
            self._match(value, context, generation, qualification, actor)
            if completed:
                self.broker.completed(context, subject=actor, trace_id=trace)
            return value.engine_model_handle
