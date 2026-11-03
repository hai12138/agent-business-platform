"""Fixed workload authentication, permanent ownership, and original single-dispatch accounting."""

from uuid import UUID

from fastapi import FastAPI, Request
from pydantic import SecretStr

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.configuration import ExactConfigurationReference as Reference

from . import codec
from .domain import Admission, BrokerError, InternalWorkloadLease, WorkloadContext, canonical, sha
from .g_domain import envelope_match_digest
from .g_evidence import successful_document_evidence
from .g_repository import PostgresWorkloadLedger
from .g_revalidation import WorkloadRevalidation
from .http import create_broker_app
from .ports import CurrentAuthority, EmbeddingTransport, SecretResolver
from .service import ContentProviderBroker


def token_digest(token: SecretStr) -> str:
    value = token.get_secret_value()
    if len(value) != 43 or any(
        c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for c in value
    ):
        raise BrokerError("content_provider_denied")
    return sha(value.encode())


class GWorkloadBroker(ContentProviderBroker):
    """/2 only. The engine never receives the internal per-command accounting lease."""

    def __init__(
        self,
        repository: PostgresWorkloadLedger,
        *,
        authority: CurrentAuthority | None = None,
        credentials: SecretResolver | None = None,
        transport: EmbeddingTransport | None = None,
    ):
        super().__init__(
            repository, authority=authority, credentials=credentials, transport=transport
        )
        self.workloads = repository

    def evidence_admission(
        self, context: WorkloadContext, *, subject: Subject, trace_id: UUID
    ) -> Admission:
        with self.repository.transaction():
            admission = self.repository.current_admission(context)
            if subject.kind is not SubjectKind.HUMAN or subject.id != context.actor_id:
                raise BrokerError("content_provider_denied")
            _, _, _, lease = self.workloads.link(admission.id)
            if self.repository.revoked(lease.id) or lease.admission_id != admission.id:
                raise BrokerError("content_provider_denied")
            successful_document_evidence(self.repository, admission, lease.id)
            if self.authority is None:
                raise BrokerError("content_provider_denied")
            self.authority.require(admission, subject, trace_id, phase="document_evidence")
            return admission

    def completion_evidence(
        self, context: WorkloadContext, *, subject: Subject, trace_id: UUID
    ) -> tuple[Reference, ...]:
        with self.repository.transaction():
            admission = self.evidence_admission(context, subject=subject, trace_id=trace_id)
            _, _, _, lease = self.workloads.link(admission.id)
            return successful_document_evidence(self.repository, admission, lease.id)

    def execute(
        self, token: SecretStr | InternalWorkloadLease, engine: UUID, raw: bytes, trace_id: UUID
    ) -> bytes:
        if not isinstance(token, SecretStr):
            raise BrokerError("content_provider_denied")
        with self.repository.transaction():
            incarnation = self.workloads.authenticate(token_digest(token), engine)
            value = codec.decode(raw, 65536)
            if set(value) not in (
                {"model", "input"},
                {"model", "input", "dimensions"},
            ) or not isinstance(value.get("model"), str):
                raise BrokerError("content_provider_invalid_request")
            binding = self.workloads.binding_for_wire(incarnation.id, value["model"])
            if (
                binding.incarnation != incarnation.reference()
                or binding.issued_at > self.repository.now()
            ):
                raise BrokerError("content_provider_denied")
            if "dimensions" in value and (
                type(value["dimensions"]) is not int or value["dimensions"] != binding.dimensions
            ):
                raise BrokerError("content_provider_invalid_request")
            inputs = value.get("input")
            if (
                not isinstance(inputs, list)
                or not 1 <= len(inputs) <= 16
                or any(type(s) is not str or not s for s in inputs)
            ):
                raise BrokerError("content_provider_invalid_request")
            try:
                if (
                    any(len(s.encode("utf-8")) > 8192 for s in inputs)
                    or sum(len(s.encode("utf-8")) for s in inputs) > 32768
                ):
                    raise ValueError
                digest = sha(canonical(inputs))
            except (ValueError, UnicodeError):
                raise BrokerError("content_provider_invalid_request") from None
            key = envelope_match_digest(
                incarnation.id, binding.wire_model, binding.dimensions, digest
            )
            owned = self.workloads.ownership(incarnation.id, key)
            if owned is None or owned.binding_id != binding.id or owned.envelope_digest != digest:
                raise BrokerError("content_provider_denied")
            consent, current_binding, manifest, lease = self.workloads.link(owned.admission_id)
            admission = self.repository.admission(owned.admission_id)
            if self.repository.now() >= binding.expires_at:
                if admission.revalidation is None:
                    raise BrokerError("content_provider_denied")
                window = self.workloads.exact(WorkloadRevalidation, admission.revalidation)
                self.workloads.validate_revalidation(window)
                if (
                    window.incarnation != incarnation.reference()
                    or window.binding != binding.reference()
                    or admission.context.purpose != "query_embedding"
                ):
                    raise BrokerError("content_provider_denied")
            if (
                (owned.consent_id, owned.lease_id) != (consent.id, lease.id)
                or current_binding != binding
                or admission.profile != "content-embedding-broker/2"
                or admission.engine_instance != engine
            ):
                raise BrokerError("content_provider_denied")
            if admission.source_manifest != manifest.reference():
                raise BrokerError("content_provider_denied")
            normalized = canonical(
                {
                    "model": admission.engine_model_handle,
                    "input": inputs,
                    "dimensions": binding.dimensions,
                }
            )
            codec.request(normalized, admission)
        # Same F reserve -> durable claim -> current/secret -> one send -> accounting semantics.
        # The wire-name adapter never creates authority or changes input bytes/order.
        result = super().execute(InternalWorkloadLease(lease), engine, normalized, trace_id)
        body = codec.decode(result, 4194304)
        if body.get("model") != admission.engine_model_handle:
            raise BrokerError("content_provider_invalid_response")
        body["model"] = binding.wire_model
        exposed = canonical(body)
        if len(exposed) > 4194304:
            raise BrokerError("content_provider_invalid_response")
        return exposed


class WorkloadCredentialIdentity:
    """The opaque /2 transport token identifies the retained engine, never a Human header."""

    def __init__(self, repository: PostgresWorkloadLedger):
        self.repository = repository

    async def require(self, request: Request) -> UUID:
        values = request.headers.getlist("authorization")
        if len(values) != 1 or not values[0].startswith("Bearer "):
            raise BrokerError("content_provider_denied")
        digest = token_digest(SecretStr(values[0][7:]))
        from starlette.concurrency import run_in_threadpool

        incarnation = await run_in_threadpool(self.repository.workload_for_token, digest)
        return incarnation.engine_instance


def create_workload_broker_app(service: GWorkloadBroker) -> FastAPI:
    return create_broker_app(service, WorkloadCredentialIdentity(service.workloads))
