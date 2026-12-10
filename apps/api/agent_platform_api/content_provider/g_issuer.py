"""Concrete current platform readers and stable command consent -> original child ledger.

No HTTP may submit an operator ceiling, deployment qualification, binding or source manifest.
Those measured/reviewed facts must already exist; absent records and empty descriptor catalogs deny.
"""

import secrets
from dataclasses import asdict
from datetime import datetime, timedelta
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.capability.egress import EgressService, TestEgressRequest
from agent_platform_api.content.configuration import ConfiguredGeneration
from agent_platform_api.content.configuration import ExactConfigurationReference as Reference
from agent_platform_api.content.configuration_service import ConfiguredGenerationService
from agent_platform_api.content.domain import FileRecord, digest
from agent_platform_api.content.live_domain import (
    LiveModelBinding,
    LiveQualification,
    LiveQualificationMaterial,
    Rc2Descriptor,
)
from agent_platform_api.events.context import event_context
from agent_platform_api.knowledge_engine.rc2_manifest import (
    TRANSFORM_PROFILE,
    derive_query_manifest,
    derive_source_manifest,
)
from agent_platform_api.knowledge_engine.rc2_source_mapping import (
    derive_markdown_mapping,
    mapped_extraction,
)
from agent_platform_api.model_credentials.domain import CredentialBinding
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_governance.domain import ModelConfiguration
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.provider_boundary import embedding_operation_endpoint

from .domain import (
    Admission,
    BrokerError,
    BudgetPolicy,
    Envelope,
    Lease,
    Purpose,
    SourceFile,
    WorkloadContext,
    canonical,
    sha,
)
from .g_domain import (
    BudgetDestinationSummary,
    BudgetModelSummary,
    BudgetOffer,
    BudgetSourceSummary,
    EnvelopeOwnership,
    MappedSourceDeclaration,
    OperatorCeiling,
    OwnerBudgetConfirmation,
    OwnerConsent,
    QualificationReceipt,
    QualifiedBinding,
    SourceManifest,
    SpendBounds,
    WorkloadIncarnation,
    envelope_match_digest,
    security_waiver_for,
)
from .g_evidence import successful_document_evidence
from .g_repository import PostgresWorkloadLedger
from .g_revalidation import WorkloadRevalidation
from .g_service import GWorkloadBroker
from .ports import Phase


def _json_binding(value: object) -> object:
    if isinstance(value, (UUID, datetime)):
        return str(value)
    if isinstance(value, dict):
        return {k: _json_binding(v) for k, v in value.items()}
    return value


def credential_reference(binding: CredentialBinding) -> Reference:
    return Reference(
        id=binding.generation,
        revision=binding.registry_revision,
        sha256=sha(canonical(_json_binding(asdict(binding)))),
    )


def model_subject(binding: QualifiedBinding) -> str:
    return sha(
        canonical(
            {
                k: getattr(binding, k).model_dump(mode="json")
                if isinstance(getattr(binding, k), Reference)
                else str(getattr(binding, k))
                for k in (
                    "model",
                    "credential",
                    "credential_generation",
                    "provider",
                    "upstream_model",
                    "endpoint",
                    "dimensions",
                )
            }
        )
    )


def transform_subject(binding: QualifiedBinding, incarnation: WorkloadIncarnation) -> str:
    return sha(
        canonical(
            {
                "engine": incarnation.engine_artifact.model_dump(mode="json"),
                "processing": binding.processing.model_dump(mode="json"),
                "model": binding.model.model_dump(mode="json"),
                "dimensions": binding.dimensions,
                "profile": TRANSFORM_PROFILE,
                "incarnation": str(incarnation.id),
                "wire_model": binding.wire_model,
                "tenant_model": binding.dataset_tenant_model_ref,
            }
        )
    )


class TrustedWorkloadIssuer:
    def __init__(
        self,
        configurations: ConfiguredGenerationService,
        models: ModelGovernanceService,
        credentials: ModelCredentialService,
        egress: PostgresEgressRepository,
        repository: PostgresWorkloadLedger,
        *,
        profiles: tuple[Rc2Descriptor, ...] = (),
    ):
        dsn = repository.dsn
        if any(
            v != dsn
            for v in (
                configurations.repository.dsn,
                models.repository.dsn,
                getattr(credentials.repository, "dsn", None),
                egress._dsn,
            )
        ):
            raise ValueError("cross_database_workload_issuer")
        self.configurations, self.content = configurations, configurations.content
        self.models, self.credentials, self.egress, self.repository = (
            models,
            credentials,
            egress,
            repository,
        )
        self.profiles = tuple(Rc2Descriptor.model_validate(p.model_dump()) for p in profiles)

    def _review(
        self,
        ref: Reference,
        kind: str,
        subject_digest: str,
        window: WorkloadRevalidation | None = None,
    ) -> QualificationReceipt:
        value = self.repository.exact(QualificationReceipt, ref)
        if window is not None:
            value = self.repository.exact(QualificationReceipt, window.current_reference(ref))
        if (
            value.kind != kind
            or value.subject_digest != subject_digest
            or not value.issued_at <= self.repository.now() < value.expires_at
        ):
            raise BrokerError("content_provider_denied")
        return value

    def _review_deadline(
        self,
        binding: QualifiedBinding,
        incarnation: WorkloadIncarnation,
        ceiling: OperatorCeiling,
        window: WorkloadRevalidation | None = None,
    ) -> datetime:
        # Immutable expiry only: repeated reads must not re-sign or extend qualification.
        references = (
            incarnation.qualification,
            incarnation.network_proof,
            binding.model_qualification,
            binding.transform_qualification,
            binding.configuration_readback,
            ceiling.tariff_qualification,
            ceiling.reviewed_evidence,
        )
        if window is not None:
            return min(
                window.expires_at,
                *(
                    self.repository.exact(
                        QualificationReceipt, window.current_reference(ref)
                    ).expires_at
                    for ref in references
                ),
            )
        return min(
            self.repository.exact(QualificationReceipt, ref).expires_at for ref in references
        )

    def _current(
        self,
        generation: ConfiguredGeneration,
        ceiling: OperatorCeiling,
        actor: Subject,
        trace: UUID,
        *,
        document_evidence: bool = False,
        revalidation: Reference | None = None,
    ) -> tuple[
        QualifiedBinding,
        WorkloadIncarnation,
        Rc2Descriptor,
        ModelConfiguration,
        tuple[tuple[FileRecord, bytes], ...],
        WorkloadRevalidation | None,
    ]:
        if actor.kind is not SubjectKind.HUMAN or actor.id != ceiling.actor_id:
            raise BrokerError("content_provider_denied")
        now = self.repository.now()
        if (
            self.repository.disabled(ceiling.id)
            or ceiling.issued_at > now
            or (not document_evidence and now >= ceiling.bounds.expires_at)
        ):
            raise BrokerError("content_provider_expired")
        current = self.configurations.read(generation.asset_id, generation.id, actor, trace)
        asset = self.content.asset(generation.asset_id, actor, trace)
        if (
            current != generation
            or asset.disabled
            or asset.environment != "TEST"
            or asset.revision != generation.source_revision
            or tuple(asset.sources) != generation.sources
        ):
            raise BrokerError("content_provider_denied")
        if (ceiling.asset_id, ceiling.generation_id) != (generation.asset_id, generation.id):
            raise BrokerError("content_provider_denied")
        self.configurations.catalog.resolve(generation.configuration.reference())
        self.content.require(
            actor,
            "knowledge_asset",
            "ingest" if ceiling.purpose == "document_embedding" else "retrieve",
            asset.id,
            "TEST",
            trace,
        )
        binding = self.repository.exact(QualifiedBinding, ceiling.binding)
        incarnation = self.repository.exact(WorkloadIncarnation, binding.incarnation)
        window = None
        ref = revalidation or ceiling.revalidation
        if ref is not None:
            window = self.repository.exact(WorkloadRevalidation, ref)
            self.repository.validate_revalidation(window)
        elif document_evidence and (now >= binding.expires_at or now >= incarnation.expires_at):
            window = self.repository.revalidation_for(
                incarnation.id, actor=actor.id, generation=generation.id
            )
        if window is not None and (
            window.binding != binding.reference()
            or window.incarnation != incarnation.reference()
            or (
                window.actor_id,
                window.asset_id,
                window.generation_id,
                window.source_digest,
                window.configuration_digest,
            )
            != (
                actor.id,
                generation.asset_id,
                generation.id,
                generation.source_digest,
                generation.configuration_digest,
            )
            or (not document_evidence and ceiling.revalidation != window.reference())
        ):
            raise BrokerError("content_provider_denied")
        deadline = window.expires_at if window else min(binding.expires_at, incarnation.expires_at)
        if binding.issued_at > now or incarnation.issued_at > now or now >= deadline:
            raise BrokerError("content_provider_expired")
        if (
            binding.model,
            binding.processing,
            binding.engine_egress,
            incarnation.engine_artifact,
        ) != (
            generation.configuration.embedding,
            generation.configuration.processing,
            generation.configuration.egress,
            generation.configuration.engine,
        ):
            raise BrokerError("content_provider_denied")
        profile = next(
            (p for p in self.profiles if p.reference() == incarnation.engine_artifact), None
        )
        if profile is None:
            raise BrokerError()
        engine_review = self._review(
            incarnation.qualification, "engine", incarnation.engine_artifact.sha256, window
        )
        network_review = self._review(
            incarnation.network_proof,
            "network",
            sha(
                canonical(
                    {
                        "engine_instance": str(incarnation.engine_instance),
                        "broker_endpoint": incarnation.broker_endpoint,
                        "artifact": incarnation.engine_artifact.model_dump(mode="json"),
                    }
                )
            ),
            window,
        )
        waiver = security_waiver_for(engine_review, network_review, incarnation)
        if waiver is not None:
            waiver.require_scope(
                actor_id=actor.id,
                asset_id=generation.asset_id,
                generation_id=generation.id,
                source_digest=generation.source_digest,
                configuration_digest=generation.configuration_digest,
                engine_instance=incarnation.engine_instance,
                engine_artifact=incarnation.engine_artifact,
            )
        model_review = self._review(
            binding.model_qualification, "model", model_subject(binding), window
        )
        transform_review = self._review(
            binding.transform_qualification,
            "transform",
            transform_subject(binding, incarnation),
            window,
        )
        if waiver is None and any(
            r.provenance == "operator_reviewed_pre_dispatch"
            for r in (model_review, transform_review)
        ):
            raise BrokerError("content_provider_denied")
        self._review(
            binding.configuration_readback,
            "binding",
            sha(
                canonical(
                    {
                        "incarnation": binding.incarnation.model_dump(mode="json"),
                        "provider_instance": binding.provider_instance,
                        "dataset_tenant_model_ref": binding.dataset_tenant_model_ref,
                        "wire_model": binding.wire_model,
                        "dimensions": binding.dimensions,
                    }
                )
            ),
            window,
        )
        self._review(
            ceiling.tariff_qualification,
            "tariff",
            sha(
                canonical(
                    {
                        "currency": ceiling.currency,
                        "numerator": ceiling.rate_numerator,
                        "denominator": ceiling.rate_denominator,
                    }
                )
            ),
            window,
        )
        model = self.models.get("registry", binding.model.id, actor, trace)
        config = model.configuration
        if (
            not isinstance(config, ModelConfiguration)
            or model.disabled
            or model.revision != binding.model.revision
            or config.type != "Embedding"
            or config.environment != "TEST"
            or sha(config.model_dump_json().encode()) != binding.model.sha256
        ):
            raise BrokerError("content_provider_denied")
        if (config.provider, config.model_id, config.endpoint) != (
            binding.provider,
            binding.upstream_model,
            binding.endpoint,
        ) or config.embedding_dimensions not in (None, binding.dimensions):
            raise BrokerError("content_provider_denied")
        key = self.credentials.use_binding(
            model.id, model.revision, binding.credential_generation, actor, trace
        )
        if credential_reference(key) != binding.credential:
            raise BrokerError("content_provider_denied")
        policies = self.egress.policies()
        for reference, destination in (
            (binding.engine_egress, binding.engine_destination_id),
            (binding.provider_egress, binding.provider_destination_id),
        ):
            self.content.require(actor, "data_egress_policy", "read", reference.id, "TEST", trace)
            policy = next((p for p in policies if p.id == reference.id), None)
            if (
                policy is None
                or policy.revision != reference.revision
                or digest(policy.model_dump(mode="json")) != reference.sha256
            ):
                raise BrokerError("content_provider_denied")
            if (
                not EgressService()
                .decide_test(
                    TestEgressRequest(
                        destination_id=destination, classifications=(ceiling.classification,)
                    ),
                    policies,
                )
                .allowed
            ):
                raise BrokerError("content_provider_denied")
        files = []
        for source in generation.sources:
            file, raw = self.content.download(source.file_id, actor, trace)
            if (
                file.environment != "TEST"
                or file.sha256 != source.sha256
                or sha(raw) != source.sha256
                or len(raw) != file.byte_length
            ):
                raise BrokerError("content_provider_denied")
            files.append((file, raw))
        # Exact reviewed source/classification, no caller downgrade to Public.
        reviewed_ref = (
            window.current_reference(ceiling.reviewed_evidence)
            if window
            else ceiling.reviewed_evidence
        )
        self.repository.exact(QualificationReceipt, ceiling.reviewed_evidence)
        reviewed = self.repository.exact(QualificationReceipt, reviewed_ref)
        if (
            reviewed.kind != "source"
            or not reviewed.issued_at <= now < reviewed.expires_at
            or reviewed.subject_digest
            != sha(
                canonical(
                    {
                        "generation": str(generation.id),
                        "source_digest": generation.source_digest,
                        "configuration_digest": generation.configuration_digest,
                        "classification": ceiling.classification,
                    }
                )
            )
        ):
            raise BrokerError("content_provider_denied")
        return binding, incarnation, profile, config, tuple(files), window

    def offer(
        self,
        generation: ConfiguredGeneration,
        actor: Subject,
        trace: UUID,
        *,
        purpose: Purpose,
        command_key: UUID,
        request_digest: str,
        query: str | None = None,
    ) -> BudgetOffer:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            ceiling = self.repository.ceiling(actor.id, generation.asset_id, generation.id, purpose)
            binding, incarnation, _, model, files, _ = self._current(
                generation, ceiling, actor, trace
            )
            if (purpose == "query_embedding") != (query is not None):
                raise BrokerError("content_provider_invalid_request")
            previous = self.repository.command_consent(actor.id, command_key)
            if previous is not None:
                if (
                    previous.offer.request_digest,
                    previous.offer.generation_id,
                    previous.offer.purpose,
                    previous.offer.query,
                ) != (request_digest, generation.id, purpose, query):
                    raise BrokerError("content_provider_conflict")
                return previous.offer
            allocations = self.repository.consent_allocations(ceiling.id)
            remaining = ceiling.bounds.model_dump()
            for field in ("max_requests", "max_input_bytes", "max_tokens", "max_cost_minor"):
                remaining[field] -= sum(getattr(c.policy, field) for c in allocations)
                if remaining[field] <= 0:
                    raise BrokerError("content_provider_budget_exhausted")
            remaining["request_max_tokens"] = min(
                remaining["request_max_tokens"], remaining["max_tokens"]
            )
            return BudgetOffer(
                actor_id=actor.id,
                asset_id=generation.asset_id,
                generation_id=generation.id,
                purpose=purpose,
                command_key=command_key,
                request_digest=request_digest,
                source_digest=generation.source_digest,
                configuration_digest=generation.configuration_digest,
                ceiling=ceiling.reference(),
                binding=binding.reference(),
                model=BudgetModelSummary(
                    registry_id=binding.model.id,
                    revision=binding.model.revision,
                    name=model.name,
                    provider=binding.provider,
                    model_id=binding.upstream_model,
                    credential_generation=binding.credential_generation,
                    dimensions=binding.dimensions,
                ),
                classification=ceiling.classification,
                destinations=(
                    BudgetDestinationSummary(
                        id=binding.engine_destination_id,
                        purpose="engine",
                        endpoint=binding.engine_endpoint,
                    ),
                    BudgetDestinationSummary(
                        id=binding.provider_destination_id,
                        purpose="provider",
                        endpoint=binding.endpoint,
                    ),
                ),
                sources=tuple(
                    BudgetSourceSummary(
                        file_id=f.id, name=f.name, sha256=f.sha256, byte_length=f.byte_length
                    )
                    for f, _ in files
                ),
                query=query,
                bounds=SpendBounds.model_validate(remaining),
                currency=ceiling.currency,
                rate_numerator=ceiling.rate_numerator,
                rate_denominator=ceiling.rate_denominator,
            )

    def confirm(
        self, offer: BudgetOffer, confirmation: OwnerBudgetConfirmation, actor: Subject, trace: UUID
    ) -> OwnerConsent:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            generation = self.configurations.read(offer.asset_id, offer.generation_id, actor, trace)
            previous = self.repository.command_consent(actor.id, offer.command_key)
            fresh = self.offer(
                generation,
                actor,
                trace,
                purpose=offer.purpose,
                command_key=offer.command_key,
                request_digest=offer.request_digest,
                query=offer.query,
            )
            if fresh != offer or confirmation.offer_digest != offer.digest():
                raise BrokerError("content_provider_conflict")
            if previous is not None:
                if previous.confirmed != confirmation:
                    raise BrokerError("content_provider_conflict")
                return previous
            now = self.repository.now()
            if confirmation.expires_at <= now:
                raise BrokerError("content_provider_expired")
            identity = uuid4()
            # Policy's approval refers to the independent operator ceiling. Owner confirmation is
            # linked separately; no self-reference/digest cycle and no model invocation evidence.
            policy = BudgetPolicy(
                id=uuid4(),
                revision=1,
                approval=offer.ceiling,
                owner_id=actor.id,
                asset_id=offer.asset_id,
                generation_id=offer.generation_id,
                purpose=offer.purpose,
                issued_at=now,
                currency=offer.currency,
                rate_numerator=offer.rate_numerator,
                rate_denominator=offer.rate_denominator,
                **confirmation.model_dump(exclude={"offer_digest"}),
            )
            consent = OwnerConsent(
                id=identity,
                offer=offer,
                confirmed=confirmation,
                policy=policy,
                trace_id=trace,
                created_at=now,
            )
            self.repository.retain(consent, actor.id, trace)
            self.repository.save_policy(policy, trace)
            return consent

    def policy(
        self,
        generation: ConfiguredGeneration,
        actor: Subject,
        trace: UUID,
        *,
        purpose: Purpose,
        command_key: UUID,
        request_digest: str,
    ) -> BudgetPolicy:
        with self.repository.transaction():
            consent = self.repository.command_consent(actor.id, command_key)
            if consent is None or (
                consent.offer.generation_id,
                consent.offer.purpose,
                consent.offer.request_digest,
            ) != (generation.id, purpose, request_digest):
                raise BrokerError()
            ceiling = self.repository.exact(OperatorCeiling, consent.offer.ceiling)
            self._current(generation, ceiling, actor, trace)
            if (
                self.repository.disabled(consent.id)
                or consent.policy.expires_at <= self.repository.now()
            ):
                raise BrokerError("content_provider_expired")
            return consent.policy

    def material(
        self,
        consent_id: UUID,
        generation: ConfiguredGeneration,
        actor: Subject,
        trace: UUID,
        *,
        document_evidence: bool = False,
        revalidation: Reference | None = None,
    ) -> LiveQualificationMaterial:
        with self.repository.transaction():
            consent = self.repository.read(OwnerConsent, consent_id)
            if document_evidence:
                admission = self.repository.document_admission(consent.id)
                if (
                    admission.context.generation_id != generation.id
                    or admission.context.actor_id != actor.id
                ):
                    raise BrokerError("content_provider_denied")
                self.require(
                    admission, actor, trace, phase="document_evidence", revalidation=revalidation
                )
                policy = consent.policy
            else:
                policy = self.policy(
                    generation,
                    actor,
                    trace,
                    purpose=consent.offer.purpose,
                    command_key=consent.offer.command_key,
                    request_digest=consent.offer.request_digest,
                )
            ceiling = self.repository.exact(OperatorCeiling, consent.offer.ceiling)
            binding, incarnation, profile, _, _, window = self._current(
                generation,
                ceiling,
                actor,
                trace,
                document_evidence=document_evidence,
                revalidation=revalidation,
            )
            return LiveQualificationMaterial(
                revalidation=window.reference() if window else None,
                security_waiver=self._review(
                    incarnation.qualification, "engine", incarnation.engine_artifact.sha256, window
                ).security_waiver,
                issuer=consent.reference(),
                generation_id=generation.id,
                asset_id=generation.asset_id,
                source_revision=generation.source_revision,
                source_digest=generation.source_digest,
                configuration_digest=generation.configuration_digest,
                profile=profile,
                engine_qualification=incarnation.qualification,
                processing=binding.processing,
                embedding=LiveModelBinding(
                    model=binding.model,
                    provider=binding.provider,
                    model_id=binding.upstream_model,
                    endpoint_digest=sha(binding.endpoint.encode()),
                    credential=binding.credential,
                    credential_generation=binding.credential_generation,
                    qualification=binding.model_qualification,
                    budget=policy.reference(),
                    egress=binding.provider_egress,
                    engine_model=binding.dataset_tenant_model_ref,
                    dimensions=binding.dimensions,
                ),
                egress=binding.engine_egress,
                issued_at=window.issued_at if window else consent.created_at,
                expires_at=min(
                    (window.expires_at if window else binding.expires_at)
                    if document_evidence
                    else policy.expires_at,
                    window.expires_at
                    if window
                    else min(binding.expires_at, incarnation.expires_at),
                    self._review_deadline(binding, incarnation, ceiling, window),
                ),
            )

    def require(
        self,
        admission: Admission,
        subject: Subject,
        trace_id: UUID,
        *,
        phase: Phase,
        revalidation: Reference | None = None,
    ) -> None:
        if admission.profile != "content-embedding-broker/2":
            raise BrokerError("content_provider_denied")
        consent, binding, manifest, lease = self.repository.link(admission.id)
        evidence = phase == "document_evidence"
        if evidence:
            successful_document_evidence(self.repository, admission, lease.id)
        generation = self.configurations.read(
            admission.context.asset_id, admission.context.generation_id, subject, trace_id
        )
        ceiling = self.repository.exact(OperatorCeiling, consent.offer.ceiling)
        current, incarnation, _, _, files, window = self._current(
            generation,
            ceiling,
            subject,
            trace_id,
            document_evidence=evidence,
            revalidation=revalidation or admission.revalidation,
        )
        if (
            current != binding
            or (
                window is not None
                and evidence
                and window.document_admission != admission.reference()
            )
            or (not evidence and admission.revalidation != ceiling.revalidation)
            or admission.expires_at > self._review_deadline(binding, incarnation, ceiling, window)
            or self.repository.disabled(consent.id)
            or admission.policy != consent.policy
            or admission.source_manifest != manifest.reference()
            or admission.engine_binding != binding.reference()
            or admission.engine_instance != incarnation.engine_instance
        ):
            raise BrokerError("content_provider_denied")
        if (
            consent.offer.actor_id,
            consent.offer.asset_id,
            consent.offer.generation_id,
            consent.offer.source_digest,
            consent.offer.configuration_digest,
            consent.offer.purpose,
        ) != (
            subject.id,
            generation.asset_id,
            generation.id,
            generation.source_digest,
            generation.configuration_digest,
            admission.context.purpose,
        ):
            raise BrokerError("content_provider_denied")
        if manifest != self._manifest(
            generation, consent, binding, incarnation, files, identity=manifest.id, window=window
        ):
            raise BrokerError("content_provider_denied")
        for name in (
            "model",
            "provider",
            "upstream_model",
            "endpoint",
            "allowed_addresses",
            "dimensions",
            "credential",
            "credential_generation",
            "model_qualification",
            "engine_egress",
            "provider_egress",
        ):
            expected = getattr(binding, name)
            if name == "endpoint":
                expected = embedding_operation_endpoint(expected)
            if getattr(admission, name) != expected:
                raise BrokerError("content_provider_denied")
        if (
            admission.sources != manifest.sources
            or admission.envelopes != manifest.envelopes
            or admission.classification != ceiling.classification
            or admission.engine_artifact != incarnation.engine_artifact
            or admission.network_proof != incarnation.network_proof
            or lease.admission_id != admission.id
            or self.repository.revoked(lease.id)
            or lease.issued_at > self.repository.now()
            or (not evidence and self.repository.now() >= lease.expires_at)
        ):
            raise BrokerError("content_provider_denied")
        self.repository.parent(
            admission.context, consent, admitting=False, document_evidence=evidence
        )
        for envelope in admission.envelopes:
            key = envelope_match_digest(
                incarnation.id, binding.wire_model, binding.dimensions, envelope.digest
            )
            owned = self.repository.ownership(incarnation.id, key)
            if owned is None or (
                owned.admission_id,
                owned.binding_id,
                owned.consent_id,
                owned.lease_id,
                owned.envelope_digest,
            ) != (admission.id, binding.id, consent.id, lease.id, envelope.digest):
                raise BrokerError("content_provider_denied")
        if phase in ("reserve", "dispatch") and admission.context.command_id is not None:
            with platform_connection(self.repository.dsn) as c:
                row = c.execute(
                    "SELECT 1 FROM platform_content.live_command_claim WHERE command_id=%s",
                    (admission.context.command_id,),
                ).fetchone()
                if row is None:
                    raise BrokerError("content_provider_denied")

    def _manifest(
        self,
        generation: ConfiguredGeneration,
        consent: OwnerConsent,
        binding: QualifiedBinding,
        incarnation: WorkloadIncarnation,
        files: tuple[tuple[FileRecord, bytes], ...],
        *,
        identity: UUID | None = None,
        window: WorkloadRevalidation | None = None,
    ) -> SourceManifest:
        # Candidates never acquire authority from observed engine requests. Current measured
        # transform + token-bound receipts, scoped to the exact incarnation, are prerequisite.
        transform = self._review(
            binding.transform_qualification,
            "transform",
            transform_subject(binding, incarnation),
            window,
        )
        mapped_sources: tuple[MappedSourceDeclaration, ...] = ()
        model = self._review(binding.model_qualification, "model", model_subject(binding), window)
        assert model.tokens_per_byte is not None and model.tokens_per_item is not None
        if consent.offer.purpose == "query_embedding":
            if consent.offer.query is None:
                raise BrokerError("content_provider_invalid_request")
            candidates = (derive_query_manifest(consent.offer.query),)
        else:
            if len(files) != 1:
                raise BrokerError("content_provider_invalid_request")
            f, raw = files[0]
            if f.media_type not in ("text/plain", "text/markdown"):
                raise BrokerError("content_provider_invalid_request")
            candidate = derive_source_manifest(
                raw, "text/plain" if f.media_type == "text/plain" else "text/markdown", f.sha256
            )
            candidates = (candidate,)
            if (
                f.media_type == "text/markdown"
                and (transform.mapped_markdown_qualified or transform.mapped_markdown_prepared)
                and not candidate.predicted_original_fidelity
            ):
                declaration = derive_markdown_mapping(
                    raw, f.sha256, binding.transform_qualification
                )
                extracted = mapped_extraction(raw, declaration)
                if candidate.predicted_readback != (
                    extracted.decode("utf-8"),
                ) or candidate.inputs != ((candidate.filename,), (extracted.decode("utf-8"),)):
                    raise BrokerError("content_provider_denied")
                source = next(s for s in generation.sources if s.file_id == f.id)
                mapped_sources = (
                    MappedSourceDeclaration(
                        source_id=source.id,
                        file_id=f.id,
                        mapping=declaration,
                    ),
                )
        envelopes = []
        for candidate in candidates:
            for inputs in candidate.inputs:
                size = sum(len(s.encode("utf-8")) for s in inputs)
                envelopes.append(
                    Envelope(
                        digest=sha(canonical(inputs)),
                        input_bytes=size,
                        items=len(inputs),
                        max_tokens=size * model.tokens_per_byte
                        + len(inputs) * model.tokens_per_item,
                    )
                )
        if len({e.digest for e in envelopes}) != len(envelopes):
            raise BrokerError("content_provider_conflict")
        p = consent.policy
        if (
            len(envelopes) > p.max_requests
            or sum(e.input_bytes for e in envelopes) > p.max_input_bytes
            or sum(e.max_tokens for e in envelopes) > p.max_tokens
            or sum(p.cost(e.max_tokens) for e in envelopes) > p.max_cost_minor
            or any(e.max_tokens > p.request_max_tokens for e in envelopes)
        ):
            raise BrokerError("content_provider_budget_exhausted")
        return SourceManifest(
            profile="rc2-source-manifest/2" if mapped_sources else "rc2-exact-text-manifest/1",
            mapped_sources=mapped_sources,
            id=identity or uuid4(),
            generation_id=generation.id,
            source_digest=generation.source_digest,
            configuration_digest=generation.configuration_digest,
            purpose=consent.offer.purpose,
            transform=binding.transform_qualification,
            sources=tuple(SourceFile(id=f.id, sha256=f.sha256) for f, _ in files),
            envelopes=tuple(envelopes),
            query_digest=sha(consent.offer.query.encode())
            if consent.offer.query is not None
            else None,
        )

    def admit(
        self, context: WorkloadContext, consent_id: UUID, actor: Subject, trace: UUID
    ) -> Admission:
        with (
            event_context(actor_id=actor.id, actor_kind=actor.kind.value, trace_id=trace),
            self.repository.transaction(),
        ):
            consent = self.repository.read(OwnerConsent, consent_id, lock=True)
            generation = self.configurations.read(
                context.asset_id, context.generation_id, actor, trace
            )
            if (
                context.actor_id,
                context.source_revision,
                context.source_digest,
                context.configuration_digest,
                context.purpose,
            ) != (
                actor.id,
                generation.source_revision,
                generation.source_digest,
                generation.configuration_digest,
                consent.offer.purpose,
            ):
                raise BrokerError("content_provider_denied")
            self.policy(
                generation,
                actor,
                trace,
                purpose=context.purpose,
                command_key=consent.offer.command_key,
                request_digest=consent.offer.request_digest,
            )
            existing = self.repository.existing(context)
            if existing is not None:
                self.require(existing, actor, trace, phase="read")
                if self.repository.link(existing.id)[0].id != consent.id:
                    raise BrokerError("content_provider_conflict")
                return existing
            ceiling = self.repository.exact(OperatorCeiling, consent.offer.ceiling)
            binding, incarnation, _, _, files, window = self._current(
                generation, ceiling, actor, trace
            )
            if window is not None:
                self.repository.require_revalidation_query_budget(
                    window, context, consent.policy.max_cost_minor
                )
            parent_until = self.repository.parent(context, consent, admitting=True)
            manifest = self._manifest(
                generation, consent, binding, incarnation, files, window=window
            )
            now = self.repository.now()
            expires = min(
                now + timedelta(seconds=300),
                self._review_deadline(binding, incarnation, ceiling, window),
                parent_until,
                consent.policy.expires_at,
                window.expires_at if window else min(binding.expires_at, incarnation.expires_at),
            )
            if expires <= now:
                raise BrokerError("content_provider_expired")
            identity = uuid4()
            admission = Admission(
                id=identity,
                profile="content-embedding-broker/2",
                revalidation=window.reference() if window else None,
                context=context,
                policy=consent.policy,
                **{
                    k: getattr(binding, k)
                    for k in (
                        "model",
                        "provider",
                        "upstream_model",
                        "allowed_addresses",
                        "dimensions",
                        "credential",
                        "credential_generation",
                        "model_qualification",
                        "engine_egress",
                        "provider_egress",
                    )
                },
                endpoint=embedding_operation_endpoint(binding.endpoint),
                source_manifest=manifest.reference(),
                sources=manifest.sources,
                classification=ceiling.classification,
                engine_artifact=incarnation.engine_artifact,
                network_proof=incarnation.network_proof,
                engine_binding=binding.reference(),
                engine_instance=incarnation.engine_instance,
                engine_model_handle="gslot-" + identity.hex,
                envelopes=manifest.envelopes,
                issued_at=now,
                expires_at=expires,
                deadline_seconds=30,
            )
            # This random accounting digest is never exported as a credential. Only an exact
            # authenticated /2 ownership lookup may construct InternalWorkloadLease.
            lease = Lease(
                id=uuid4(),
                admission_id=identity,
                token_digest=sha(secrets.token_bytes(32)),
                issued_at=now,
                expires_at=expires,
            )
            self.repository.retain(manifest, actor.id, trace)
            self.repository.save_admission(admission, trace)
            self.repository.save_lease(lease, trace)
            self.repository.save_link(
                identity, consent.id, binding.id, manifest.id, lease.id, actor.id, trace
            )
            for envelope in manifest.envelopes:
                self.repository.own(
                    EnvelopeOwnership(
                        incarnation_id=incarnation.id,
                        binding_id=binding.id,
                        match_digest=envelope_match_digest(
                            incarnation.id, binding.wire_model, binding.dimensions, envelope.digest
                        ),
                        envelope_digest=envelope.digest,
                        admission_id=identity,
                        consent_id=consent.id,
                        lease_id=lease.id,
                        trace_id=trace,
                    ),
                    actor.id,
                )
            self.require(admission, actor, trace, phase="admit")
            return admission


class GQualifiedEvidence:
    """Explicit consent-bound first issue and exact retained material reread; never selects one."""

    def __init__(self, issuer: TrustedWorkloadIssuer, consent_id: UUID | None = None):
        self.issuer, self.consent_id = issuer, consent_id

    def read(
        self, generation: ConfiguredGeneration, actor: Subject, trace: UUID
    ) -> LiveQualificationMaterial:
        if self.consent_id is None:
            raise BrokerError()
        consent = self.issuer.repository.read(OwnerConsent, self.consent_id)
        if consent.offer.actor_id != actor.id:
            raise BrokerError("content_provider_denied")
        return self.issuer.material(consent.id, generation, actor, trace)

    def read_qualified(
        self,
        generation: ConfiguredGeneration,
        actor: Subject,
        trace: UUID,
        material: LiveQualificationMaterial,
    ) -> LiveQualificationMaterial:
        with self.issuer.repository.transaction():
            # Independent publisher reads its own current asset/File permissions. The retained
            # producer's current owner-only authorities are also rechecked, without new spend.
            self.issuer.configurations.read(generation.asset_id, generation.id, actor, trace)
            for source in generation.sources:
                self.issuer.content.download(source.file_id, actor, trace)
            consent = self.issuer.repository.exact(OwnerConsent, material.issuer)
            producer = Subject(kind=SubjectKind.HUMAN, id=consent.offer.actor_id)
            if material.revalidation is None:
                current = self.issuer.material(
                    consent.id,
                    generation,
                    producer,
                    trace,
                    document_evidence=material.expires_at > consent.policy.expires_at,
                )
            else:
                current = self.issuer.material(
                    consent.id,
                    generation,
                    producer,
                    trace,
                    document_evidence=material.expires_at > consent.policy.expires_at,
                    revalidation=material.revalidation,
                )
            if current != material:
                raise BrokerError("content_provider_denied")
            return current

    def read_document_evidence(
        self,
        generation: ConfiguredGeneration,
        actor: Subject,
        trace: UUID,
        original: LiveQualificationMaterial,
    ) -> LiveQualificationMaterial:
        with self.issuer.repository.transaction():
            self.issuer.configurations.read(generation.asset_id, generation.id, actor, trace)
            for source in generation.sources:
                self.issuer.content.download(source.file_id, actor, trace)
            consent = self.issuer.repository.exact(OwnerConsent, original.issuer)
            producer = Subject(kind=SubjectKind.HUMAN, id=consent.offer.actor_id)
            current = self.issuer.material(
                consent.id, generation, producer, trace, document_evidence=True
            )
            changes: dict[str, object] = {"expires_at": original.expires_at}
            if current.revalidation is not None:
                changes.update(
                    issued_at=original.issued_at,
                    security_waiver=original.security_waiver,
                    revalidation=original.revalidation,
                )
            if (
                current.model_copy(update=changes) != original
                or current.expires_at < original.expires_at
            ):
                raise BrokerError("content_provider_denied")
            return current

    def fidelity(
        self,
        generation: ConfiguredGeneration,
        qualification: LiveQualification,
        actor: Subject,
        trace: UUID,
        context: WorkloadContext,
    ) -> tuple[MappedSourceDeclaration, ...]:
        """Read the exact pre-dispatch declaration, never infer permission from readback."""
        with self.issuer.repository.transaction():
            self.read_qualified(generation, actor, trace, qualification.material)
            if (
                context.purpose != "document_embedding"
                or context.actor_id != actor.id
                or qualification.actor_id != actor.id
            ):
                raise BrokerError("content_provider_denied")
            admission = self.issuer.repository.current_admission(context)
            self.issuer.require(admission, actor, trace, phase="document_evidence")
            consent, binding, manifest, _ = self.issuer.repository.link(admission.id)
            if (
                consent.reference() != qualification.material.issuer
                or admission.context != context
                or manifest.reference() != admission.source_manifest
                or manifest.transform != binding.transform_qualification
            ):
                raise BrokerError("content_provider_denied")
            return manifest.mapped_sources


class GExecutionGuard:
    """Concrete /2 read bridge: return verified tenant model ref, never the internal alias."""

    query_supported = True

    def __init__(self, broker: GWorkloadBroker) -> None:
        from .g_service import GWorkloadBroker

        if not isinstance(broker, GWorkloadBroker):
            raise BrokerError("content_provider_denied")
        self.broker = broker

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
        from agent_platform_api.content.live_provider import BrokerExecutionGuard

        with self.broker.repository.transaction():
            value = (
                self.broker.evidence_admission(context, subject=actor, trace_id=trace)
                if completed and context.purpose == "document_embedding"
                else self.broker.current(context, subject=actor, trace_id=trace)
            )
            BrokerExecutionGuard._match(value, context, generation, qualification, actor)
            consent, binding, manifest, lease = self.broker.workloads.link(value.id)
            if (
                value.profile != "content-embedding-broker/2"
                or qualification.material.issuer != consent.reference()
                or qualification.material.embedding.engine_model != binding.dataset_tenant_model_ref
            ):
                raise BrokerError("content_provider_denied")
            if completed:
                if context.purpose == "document_embedding":
                    self.broker.completion_evidence(context, subject=actor, trace_id=trace)
                else:
                    self.broker.completed(context, subject=actor, trace_id=trace)
            return binding.dataset_tenant_model_ref
