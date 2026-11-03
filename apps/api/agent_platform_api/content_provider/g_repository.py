"""G immutable facts; no constructor DDL, secret persistence, or public mutation route."""

from datetime import datetime
from typing import TypeVar
from uuid import UUID

from psycopg import sql
from psycopg.types.json import Jsonb

from agent_platform_api.content.configuration import ExactConfigurationReference as Reference
from agent_platform_api.persistence.connection import platform_connection

from .domain import Admission, BrokerError, Lease, WorkloadContext
from .g_domain import (
    EnvelopeOwnership,
    OperatorCeiling,
    OwnerConsent,
    QualificationReceipt,
    QualifiedBinding,
    Referenced,
    SourceManifest,
    WorkloadIncarnation,
)
from .g_revalidation import WorkloadRevalidation, validate_revalidated_proof
from .repository import PostgresContentProviderLedger

T = TypeVar("T", bound=Referenced)
TABLES = {
    QualificationReceipt: "g_qualification",
    WorkloadIncarnation: "g_incarnation",
    QualifiedBinding: "g_binding",
    OperatorCeiling: "g_ceiling",
    OwnerConsent: "g_consent",
    SourceManifest: "g_manifest",
    WorkloadRevalidation: "g_revalidation",
}


class PostgresWorkloadLedger(PostgresContentProviderLedger):
    def revalidation_for(
        self, incarnation: UUID, *, actor: UUID | None = None, generation: UUID | None = None
    ) -> WorkloadRevalidation | None:
        """One explicit retained window, never mint or select a latest expired successor."""
        with platform_connection(self.dsn) as c:
            # Old installations keep their previous default-off behavior before the increment.
            installed = c.execute(
                "SELECT to_regclass('platform_content_provider.g_revalidation')"
            ).fetchone()
            if installed is None or installed[0] is None:
                return None
            rows = c.execute(
                "SELECT id FROM platform_content_provider.g_revalidation WHERE "
                "payload#>>'{incarnation,id}'=%s AND "
                "(payload->>'issued_at')::timestamptz<=clock_timestamp() AND "
                "(payload->>'expires_at')::timestamptz>clock_timestamp() AND NOT EXISTS "
                "(SELECT 1 FROM platform_content_provider.g_revocation r "
                "WHERE r.fact_id=g_revalidation.id)",
                (str(incarnation),),
            ).fetchall()
        if not rows:
            return None
        if len(rows) != 1:
            raise BrokerError("content_provider_denied")
        value = self.read(WorkloadRevalidation, rows[0][0])
        if (actor is not None and value.actor_id != actor) or (
            generation is not None and value.generation_id != generation
        ):
            raise BrokerError("content_provider_denied")
        self.validate_revalidation(value)
        return value

    def validate_revalidation(self, value: WorkloadRevalidation) -> None:
        from .g_evidence import successful_document_evidence

        now = self.now()
        if self.disabled(value.id) or not value.issued_at <= now < value.expires_at:
            raise BrokerError("content_provider_expired")
        incarnation = self.exact(WorkloadIncarnation, value.incarnation)
        binding = self.exact(QualifiedBinding, value.binding)
        admission = self.admission(value.document_admission.id)
        consent, retained_binding, _, lease = self.link(admission.id)
        ceiling = self.exact(OperatorCeiling, consent.offer.ceiling)
        if (
            admission.reference() != value.document_admission
            or admission.engine_binding != value.binding
            or binding != retained_binding
            or binding.incarnation != value.incarnation
            or admission.revalidation is not None
            or self.revoked(lease.id)
            or self.disabled(consent.id)
            or (
                admission.context.actor_id,
                admission.context.asset_id,
                admission.context.generation_id,
                admission.context.source_digest,
                admission.context.configuration_digest,
            )
            != (
                value.actor_id,
                value.asset_id,
                value.generation_id,
                value.source_digest,
                value.configuration_digest,
            )
            or admission.policy.currency != value.currency
            or admission.issued_at >= value.issued_at
        ):
            raise BrokerError("content_provider_denied")
        completed = successful_document_evidence(self, admission, lease.id)
        if set(completed) != set(value.completions):
            raise BrokerError("content_provider_denied")
        self.parent(admission.context, consent, admitting=False, document_evidence=True)
        references = (
            incarnation.qualification,
            incarnation.network_proof,
            binding.model_qualification,
            binding.transform_qualification,
            binding.configuration_readback,
            ceiling.tariff_qualification,
            ceiling.reviewed_evidence,
        )
        if tuple(p.original for p in value.proofs) != references:
            raise BrokerError("content_provider_denied")
        for proof in value.proofs:
            validate_revalidated_proof(
                value,
                proof,
                self.exact(QualificationReceipt, proof.original),
                self.exact(QualificationReceipt, proof.current),
                now,
            )
        from .g_domain import security_waiver_for

        security_waiver_for(
            self.exact(QualificationReceipt, value.proofs[0].current),
            self.exact(QualificationReceipt, value.proofs[1].current),
            incarnation,
        )
        if len(admission.envelopes) + 1 > value.max_total_requests:
            raise BrokerError("content_provider_budget_exhausted")
        spent = 0
        for completion in completed:
            result = self.completion(completion.id)
            if result is None or result.usage is None:
                raise BrokerError("content_provider_unknown")
            spent += result.usage.cost_minor
        if spent >= value.max_total_cost_minor:
            raise BrokerError("content_provider_budget_exhausted")

    def require_revalidation_query_budget(
        self, value: WorkloadRevalidation, context: WorkloadContext, policy_cost: int
    ) -> None:
        """Serialize against the original identity, including earlier windows and unknowns."""
        self.validate_revalidation(value)
        if context.purpose != "query_embedding" or (
            context.actor_id,
            context.asset_id,
            context.generation_id,
        ) != (value.actor_id, value.asset_id, value.generation_id):
            raise BrokerError("content_provider_denied")
        with platform_connection(self.dsn) as c:
            self.read(WorkloadIncarnation, value.incarnation.id, lock=True)
            rows = c.execute(
                "SELECT id FROM platform_content_provider.admission WHERE generation_id=%s",
                (value.generation_id,),
            ).fetchall()
        # A retained admission, even with no dispatch or an expired lease, holds allocation.
        if {row[0] for row in rows} != {value.document_admission.id}:
            raise BrokerError("content_provider_budget_exhausted")
        original = self.admission(value.document_admission.id)
        cost = 0
        for reservation in self.reservations(original.id):
            result = self.completion(reservation.id)
            if result is None or result.usage is None or result.disposition != "succeeded":
                raise BrokerError("content_provider_unknown")
            cost += result.usage.cost_minor
        if cost + policy_cost > value.max_total_cost_minor:
            raise BrokerError("content_provider_budget_exhausted")

    def read(self, kind: type[T], identity: UUID, *, lock: bool = False) -> T:
        table = TABLES[kind]
        with platform_connection(self.dsn) as c:
            query = sql.SQL(
                "SELECT payload FROM platform_content_provider.{} WHERE id=%s"
                + (" FOR UPDATE" if lock else "")
            ).format(sql.Identifier(table))
            row = c.execute(query, (identity,)).fetchone()
        if row is None:
            raise BrokerError()
        value = kind.model_validate(row[0])
        if value.id != identity:
            raise BrokerError("content_provider_conflict")
        return value

    def exact(self, kind: type[T], reference: Reference) -> T:
        value = self.read(kind, reference.id)
        if value.reference() != reference or self.disabled(reference.id):
            raise BrokerError("content_provider_denied")
        return value

    def retain(self, value: Referenced, actor: UUID, trace: UUID) -> None:
        table = TABLES[type(value)]
        payload = value.model_dump(mode="json")
        with platform_connection(self.dsn) as c:
            row = c.execute(
                sql.SQL("SELECT payload FROM platform_content_provider.{} WHERE id=%s").format(
                    sql.Identifier(table)
                ),
                (value.id,),
            ).fetchone()
            if row:
                if row[0] != payload:
                    raise BrokerError("content_provider_conflict")
                return
            event = self.content.event("content_provider." + table, value.id, actor, trace)
            c.execute(
                sql.SQL(
                    "INSERT INTO platform_content_provider.{} (id,payload,event_id) VALUES "
                    "(%s,%s,%s)"
                ).format(sql.Identifier(table)),
                (value.id, Jsonb(payload), event),
            )

    def disabled(self, identity: UUID) -> bool:
        with platform_connection(self.dsn) as c:
            return (
                c.execute(
                    "SELECT 1 FROM platform_content_provider.g_revocation WHERE fact_id=%s",
                    (identity,),
                ).fetchone()
                is not None
            )

    def disable(self, identity: UUID, actor: UUID, trace: UUID) -> None:
        with platform_connection(self.dsn) as c:
            if self.disabled(identity):
                return
            event = self.content.event("content_provider.g_disabled", identity, actor, trace)
            c.execute(
                "INSERT INTO platform_content_provider.g_revocation(fact_id,event_id) VALUES "
                "(%s,%s)",
                (identity, event),
            )

    def workload_for_token(self, token_digest: str) -> WorkloadIncarnation:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT id FROM platform_content_provider.g_incarnation WHERE "
                "payload->>'token_digest'=%s",
                (token_digest,),
            ).fetchall()
        if len(rows) != 1:
            raise BrokerError("content_provider_denied")
        value = self.read(WorkloadIncarnation, rows[0][0])
        return self.authenticate(token_digest, value.engine_instance)

    def authenticate(self, token_digest: str, engine: UUID) -> WorkloadIncarnation:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT id FROM platform_content_provider.g_incarnation WHERE "
                "payload->>'token_digest'=%s AND (payload->>'engine_instance')::uuid=%s",
                (token_digest, engine),
            ).fetchall()
        if len(rows) != 1:
            raise BrokerError("content_provider_denied")
        result = self.read(WorkloadIncarnation, rows[0][0])
        if self.disabled(result.id) or result.issued_at > self.now():
            raise BrokerError("content_provider_denied")
        if self.now() >= result.expires_at and self.revalidation_for(result.id) is None:
            raise BrokerError("content_provider_denied")
        return result

    def binding_for_wire(self, incarnation: UUID, wire: str) -> QualifiedBinding:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT id FROM platform_content_provider.g_binding WHERE "
                "payload#>>'{incarnation,id}'=%s AND payload->>'wire_model'=%s",
                (str(incarnation), wire),
            ).fetchall()
        if len(rows) != 1:
            raise BrokerError("content_provider_denied")
        value = self.read(QualifiedBinding, rows[0][0])
        return self.exact(QualifiedBinding, value.reference())

    def ceiling(self, actor: UUID, asset: UUID, generation: UUID, purpose: str) -> OperatorCeiling:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT id FROM platform_content_provider.g_ceiling WHERE "
                "payload->>'actor_id'=%s AND payload->>'asset_id'=%s AND "
                "payload->>'generation_id'=%s AND payload->>'purpose'=%s AND "
                "(payload#>>'{bounds,expires_at}')::timestamptz>clock_timestamp() AND NOT "
                "EXISTS(SELECT 1 FROM platform_content_provider.g_revocation r WHERE "
                "r.fact_id=g_ceiling.id)",
                (str(actor), str(asset), str(generation), purpose),
            ).fetchall()
        if len(rows) != 1:
            raise BrokerError()
        return self.read(OperatorCeiling, rows[0][0], lock=True)

    def command_consent(self, actor: UUID, key: UUID) -> OwnerConsent | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT id FROM platform_content_provider.g_consent WHERE "
                "payload#>>'{offer,actor_id}'=%s AND payload#>>'{offer,command_key}'=%s",
                (str(actor), str(key)),
            ).fetchone()
        return self.read(OwnerConsent, row[0]) if row else None

    def consent_allocations(self, ceiling: UUID) -> tuple[OwnerConsent, ...]:
        with platform_connection(self.dsn) as c:
            self.read(OperatorCeiling, ceiling, lock=True)
            rows = c.execute(
                "SELECT id FROM platform_content_provider.g_consent WHERE "
                "payload#>>'{offer,ceiling,id}'=%s",
                (str(ceiling),),
            ).fetchall()
        return tuple(self.read(OwnerConsent, r[0]) for r in rows)

    def save_link(
        self,
        admission: UUID,
        consent: UUID,
        binding: UUID,
        manifest: UUID,
        lease: UUID,
        actor: UUID,
        trace: UUID,
    ) -> None:
        with platform_connection(self.dsn) as c:
            event = self.content.event("content_provider.g_link", admission, actor, trace)
            c.execute(
                "INSERT INTO "
                "platform_content_provider.g_admission_link(admission_id,consent_id,binding_id,manifest_id,lease_id,event_id)"
                " VALUES (%s,%s,%s,%s,%s,%s)",
                (admission, consent, binding, manifest, lease, event),
            )

    def link(self, admission: UUID) -> tuple[OwnerConsent, QualifiedBinding, SourceManifest, Lease]:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT consent_id,binding_id,manifest_id,lease_id FROM "
                "platform_content_provider.g_admission_link WHERE admission_id=%s",
                (admission,),
            ).fetchone()
            if row is None:
                raise BrokerError()
            token = c.execute(
                "SELECT token_digest FROM platform_content_provider.lease WHERE id=%s AND "
                "admission_id=%s",
                (row[3], admission),
            ).fetchone()
            if token is None:
                raise BrokerError()
        return (
            self.read(OwnerConsent, row[0]),
            self.read(QualifiedBinding, row[1]),
            self.read(SourceManifest, row[2]),
            self.lease(token[0]),
        )

    def own(self, value: EnvelopeOwnership, actor: UUID) -> None:
        with platform_connection(self.dsn) as c:
            old = self.ownership(value.incarnation_id, value.match_digest)
            if old is not None:
                if old != value:
                    raise BrokerError("content_provider_conflict")
                return
            event = self.content.event(
                "content_provider.g_ownership", value.admission_id, actor, value.trace_id
            )
            c.execute(
                "INSERT INTO "
                "platform_content_provider.g_ownership(incarnation_id,match_digest,admission_id,payload,event_id)"
                " VALUES (%s,%s,%s,%s,%s)",
                (
                    value.incarnation_id,
                    value.match_digest,
                    value.admission_id,
                    Jsonb(value.model_dump(mode="json")),
                    event,
                ),
            )

    def ownership(self, incarnation: UUID, digest: str) -> EnvelopeOwnership | None:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT payload FROM platform_content_provider.g_ownership WHERE "
                "incarnation_id=%s AND match_digest=%s FOR UPDATE",
                (incarnation, digest),
            ).fetchall()
        if len(rows) > 1:
            raise BrokerError("content_provider_conflict")
        return EnvelopeOwnership.model_validate(rows[0][0]) if rows else None

    def existing(self, context: WorkloadContext) -> Admission | None:
        from .domain import canonical, sha

        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT id FROM platform_content_provider.admission WHERE context_digest=%s FOR"
                " UPDATE",
                (sha(canonical(context.model_dump(mode="json"))),),
            ).fetchone()
        return self.admission(row[0]) if row else None

    def document_admission(self, consent_id: UUID) -> Admission:
        with platform_connection(self.dsn) as c:
            rows = c.execute(
                "SELECT admission_id FROM platform_content_provider.g_admission_link "
                "WHERE consent_id=%s",
                (consent_id,),
            ).fetchall()
        if len(rows) != 1:
            raise BrokerError("content_provider_denied")
        result = self.admission(rows[0][0])
        if result.context.purpose != "document_embedding":
            raise BrokerError("content_provider_denied")
        return result

    def parent(
        self,
        context: WorkloadContext,
        consent: OwnerConsent,
        *,
        admitting: bool,
        document_evidence: bool = False,
    ) -> datetime:
        """Validate original immutable parent. Dispatch uses F current_parent as well."""

        from agent_platform_api.content.processing import ProcessingState

        if document_evidence and (admitting or context.purpose != "document_embedding"):
            raise BrokerError("content_provider_denied")
        with platform_connection(self.dsn) as c:
            if context.command_id is not None:
                row = c.execute(
                    "SELECT "
                    "actor_id,asset_id,generation_id,command_key,request_digest,payload,operation"
                    " FROM platform_content.live_command WHERE id=%s FOR UPDATE",
                    (context.command_id,),
                ).fetchone()
                if row is None or (
                    row[0],
                    row[1],
                    row[2],
                    row[3],
                    row[4],
                    row[5]["body"].get("query"),
                    row[6],
                ) != (
                    context.actor_id,
                    context.asset_id,
                    context.generation_id,
                    consent.offer.command_key,
                    consent.offer.request_digest,
                    consent.offer.query,
                    "retrieve",
                ):
                    raise BrokerError("content_provider_denied")
                if (
                    admitting
                    and c.execute(
                        "SELECT 1 FROM platform_content.live_command_claim WHERE command_id=%s",
                        (context.command_id,),
                    ).fetchone()
                ):
                    raise BrokerError("content_provider_denied")
                return consent.policy.expires_at
            process = c.execute(
                "SELECT q.id,q.qualification_id FROM "
                "platform_content.live_publication_command q JOIN "
                "platform_content.live_publication_claim x ON x.command_id=q.id WHERE "
                "q.actor_id=%s AND q.asset_id=%s AND q.generation_id=%s AND q.command_key=%s "
                "AND q.request_digest=%s AND q.operation='process'",
                (
                    context.actor_id,
                    context.asset_id,
                    context.generation_id,
                    consent.offer.command_key,
                    consent.offer.request_digest,
                ),
            ).fetchall()
            if len(process) != 1:
                raise BrokerError("content_provider_denied")
            row = c.execute(
                "SELECT state FROM platform_content.processing_journal WHERE intent_id=%s AND "
                "state_revision=%s",
                (context.target_id, context.state_revision),
            ).fetchone()
            if row is None:
                raise BrokerError("content_provider_denied")
            state = ProcessingState.model_validate(row[0])
            if (
                (
                    state.generation_id,
                    state.asset_id,
                    state.source_revision,
                    state.attempt_id,
                    state.fence,
                    state.state,
                )
                != (
                    context.generation_id,
                    context.asset_id,
                    context.source_revision,
                    context.attempt_id,
                    context.fence,
                    "dispatching",
                )
                or state.cancel_requested
                or not isinstance(state.lease_until, datetime)
            ):
                raise BrokerError("content_provider_denied")
            if document_evidence:
                from agent_platform_api.content.domain import digest
                from agent_platform_api.content.live_domain import LiveQualification

                origin_row = c.execute(
                    "SELECT q.payload,q.digest,EXISTS(SELECT 1 FROM "
                    "platform_content.live_qualification_revocation r "
                    "WHERE r.qualification_id=q.id) "
                    "FROM platform_content.live_processing_admission a JOIN "
                    "platform_content.live_qualification q ON q.id=a.qualification_id "
                    "WHERE a.target_id=%s AND a.state_revision=%s",
                    (context.target_id, context.state_revision),
                ).fetchone()
                if origin_row is None or origin_row[2] or digest(origin_row[0]) != origin_row[1]:
                    raise BrokerError("content_provider_denied")
                origin = LiveQualification.model_validate(origin_row[0])
                if (
                    origin.id != process[0][1]
                    or origin.actor_id != context.actor_id
                    or origin.material.issuer != consent.reference()
                    or origin.material.issued_at > self.now()
                    or (
                        origin.material.asset_id,
                        origin.material.generation_id,
                        origin.material.source_revision,
                        origin.material.source_digest,
                        origin.material.configuration_digest,
                    )
                    != (
                        context.asset_id,
                        context.generation_id,
                        context.source_revision,
                        context.source_digest,
                        context.configuration_digest,
                    )
                ):
                    raise BrokerError("content_provider_denied")
                latest_row = c.execute(
                    "SELECT state FROM platform_content.processing_journal WHERE intent_id=%s "
                    "ORDER BY state_revision DESC LIMIT 1",
                    (context.target_id,),
                ).fetchone()
                if latest_row is None:
                    raise BrokerError("content_provider_denied")
                latest = ProcessingState.model_validate(latest_row[0])
                if (
                    latest.state not in ("pending_verification", "complete")
                    or latest.cancel_requested
                    or (
                        latest.generation_id,
                        latest.asset_id,
                        latest.source_revision,
                        latest.attempt_id,
                        latest.fence,
                    )
                    != (
                        state.generation_id,
                        state.asset_id,
                        state.source_revision,
                        state.attempt_id,
                        state.fence,
                    )
                ):
                    raise BrokerError("content_provider_denied")
            elif state.lease_until <= self.now():
                raise BrokerError("content_provider_expired")
            return state.lease_until
