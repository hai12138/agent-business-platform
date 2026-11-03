"""Finite deployment-operator import and one-shot public model provisioning authority.

There is no HTTP route or environment discovery. Explicit reviewed digests are supplied by
trusted local composition. Empty approvals cannot register a fact, issue budget or provision.
Artifact bytes are hashed in memory, never persisted here; credentials are never artifacts.
"""

import secrets
from collections.abc import Mapping
from datetime import datetime
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb
from pydantic import SecretStr

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.configuration import ExactConfigurationReference as Reference
from agent_platform_api.events.context import event_context
from agent_platform_api.knowledge_engine.rc2_provisioning import ProvisionedModel, ProvisioningPlan
from agent_platform_api.persistence.connection import platform_connection

from .domain import BrokerError, canonical, sha
from .g_domain import (
    IssuedWorkload,
    OperatorCeiling,
    QualificationReceipt,
    QualifiedBinding,
    Referenced,
    WorkloadIncarnation,
    security_waiver_for,
)
from .g_repository import PostgresWorkloadLedger
from .g_revalidation import WorkloadRevalidation


def plan_digest(plan: ProvisioningPlan) -> str:
    plan.validate()
    return sha(
        canonical(
            {
                "incarnation_id": str(plan.incarnation_id),
                "tenant_id": plan.tenant_id,
                "provider_id": plan.provider_id,
                "wire_model": plan.wire_model,
                "broker_endpoint": plan.broker_endpoint,
                "max_tokens": plan.max_tokens,
            }
        )
    )


def prepare_workload(
    *,
    engine_instance: UUID,
    broker_endpoint: str,
    engine_artifact: Reference,
    network_proof: Reference,
    qualification: Reference,
    issued_at: datetime,
    expires_at: datetime,
) -> IssuedWorkload:
    token = SecretStr(secrets.token_urlsafe(32))
    return IssuedWorkload(
        incarnation=WorkloadIncarnation(
            id=uuid4(),
            engine_instance=engine_instance,
            token_digest=sha(token.get_secret_value().encode()),
            broker_endpoint=broker_endpoint,
            engine_artifact=engine_artifact,
            network_proof=network_proof,
            qualification=qualification,
            issued_at=issued_at,
            expires_at=expires_at,
        ),
        credential=token,
    )


class ReviewedOperatorImport:
    def __init__(
        self,
        repository: PostgresWorkloadLedger,
        operator: Subject,
        trace: UUID,
        *,
        approved_digests: frozenset[str] = frozenset(),
    ):
        if operator.kind is not SubjectKind.HUMAN or len(approved_digests) > 100:
            raise BrokerError("content_provider_denied")
        self.repository, self.operator, self.trace = repository, operator, trace
        self.approved = frozenset(approved_digests)

    def retain(
        self, fact: Referenced, *, artifacts: Mapping[str, bytes] | None = None
    ) -> Reference:
        if (
            not isinstance(
                fact,
                (
                    QualificationReceipt,
                    WorkloadIncarnation,
                    QualifiedBinding,
                    OperatorCeiling,
                    WorkloadRevalidation,
                ),
            )
            or fact.reference().sha256 not in self.approved
        ):
            raise BrokerError("content_provider_denied")
        if isinstance(fact, (QualificationReceipt, WorkloadRevalidation)):
            if (
                (fact.reviewer_id if isinstance(fact, QualificationReceipt) else fact.actor_id)
                != self.operator.id
                or artifacts is None
                or set(artifacts) != set(fact.artifact_digests)
                or any(
                    type(raw) is not bytes or not 0 < len(raw) <= 8388608 or sha(raw) != key
                    for key, raw in artifacts.items()
                )
            ):
                raise BrokerError("content_provider_denied")
        elif artifacts is not None:
            raise BrokerError("content_provider_denied")
        with (
            event_context(actor_id=self.operator.id, actor_kind="human", trace_id=self.trace),
            self.repository.transaction(),
        ):
            if isinstance(fact, WorkloadRevalidation):
                self.repository.read(WorkloadIncarnation, fact.incarnation.id, lock=True)
                self.repository.validate_revalidation(fact)
            self.repository.retain(fact, self.operator.id, self.trace)
        return fact.reference()

    def current(self, plan: ProvisioningPlan, qualification: Reference) -> None:
        if plan_digest(plan) not in self.approved:
            raise BrokerError("content_provider_denied")
        inc = self.repository.read(WorkloadIncarnation, plan.incarnation_id)
        engine = self.repository.exact(QualificationReceipt, inc.qualification)
        network = self.repository.exact(QualificationReceipt, inc.network_proof)
        security_waiver_for(engine, network, inc)
        now = self.repository.now()
        if (
            qualification != inc.qualification
            or self.repository.disabled(inc.id)
            or plan.broker_endpoint != inc.broker_endpoint
            or not inc.issued_at <= now < inc.expires_at
            or engine.kind != "engine"
            or network.kind != "network"
            or engine.subject_digest != inc.engine_artifact.sha256
            or network.subject_digest
            != sha(
                canonical(
                    {
                        "engine_instance": str(inc.engine_instance),
                        "broker_endpoint": inc.broker_endpoint,
                        "artifact": inc.engine_artifact.model_dump(mode="json"),
                    }
                )
            )
            or any(not q.issued_at <= now < q.expires_at for q in (engine, network))
        ):
            raise BrokerError("content_provider_denied")

    def reserve_create(self, plan: ProvisioningPlan, qualification: Reference) -> None:
        from agent_platform_api.persistence.connection import require_standalone_dispatch

        require_standalone_dispatch()
        with (
            event_context(actor_id=self.operator.id, actor_kind="human", trace_id=self.trace),
            self.repository.transaction(),
        ):
            self.current(plan, qualification)
            with platform_connection(self.repository.dsn) as c:
                self.repository.read(WorkloadIncarnation, plan.incarnation_id, lock=True)
                if c.execute(
                    "SELECT 1 FROM platform_content_provider.g_provision_attempt WHERE "
                    "incarnation_id=%s",
                    (plan.incarnation_id,),
                ).fetchone():
                    raise BrokerError("content_provider_conflict")
                event = self.repository.content.event(
                    "content_provider.g_provision_attempt",
                    plan.incarnation_id,
                    self.operator.id,
                    self.trace,
                )
                c.execute(
                    "INSERT INTO "
                    "platform_content_provider.g_provision_attempt(incarnation_id,plan_digest,payload,event_id)"
                    " VALUES (%s,%s,%s,%s)",
                    (
                        plan.incarnation_id,
                        plan_digest(plan),
                        Jsonb(
                            {
                                "provider_id": plan.provider_id,
                                "tenant_id": plan.tenant_id,
                                "wire_model": plan.wire_model,
                                "broker_endpoint": plan.broker_endpoint,
                                "max_tokens": plan.max_tokens,
                            }
                        ),
                        event,
                    ),
                )
        # This method must commit before network dispatch. No surrounding transaction is allowed.
        from agent_platform_api.persistence.connection import require_standalone_dispatch

        require_standalone_dispatch()

    def require_attempt(self, plan: ProvisioningPlan, qualification: Reference) -> None:
        self.current(plan, qualification)
        with platform_connection(self.repository.dsn) as c:
            if (
                c.execute(
                    "SELECT 1 FROM platform_content_provider.g_provision_attempt WHERE "
                    "incarnation_id=%s AND plan_digest=%s",
                    (plan.incarnation_id, plan_digest(plan)),
                ).fetchone()
                is None
            ):
                raise BrokerError("content_provider_denied")

    def retain_binding(
        self, plan: ProvisioningPlan, result: ProvisionedModel, binding: QualifiedBinding
    ) -> Reference:
        inc = self.repository.read(WorkloadIncarnation, plan.incarnation_id)
        self.current(plan, inc.qualification)
        if (
            result.incarnation_id,
            result.tenant_id,
            result.provider_id,
            result.instance_name,
            result.wire_model,
            result.broker_endpoint,
            result.max_tokens,
        ) != (
            plan.incarnation_id,
            plan.tenant_id,
            plan.provider_id,
            plan.instance_name,
            plan.wire_model,
            plan.broker_endpoint,
            plan.max_tokens,
        ) or (
            binding.incarnation,
            binding.provider_instance,
            binding.dataset_tenant_model_ref,
            binding.wire_model,
        ) != (
            inc.reference(),
            result.provider_instance_id,
            result.dataset_tenant_model_ref,
            result.wire_model,
        ):
            raise BrokerError("content_provider_denied")
        with platform_connection(self.repository.dsn) as c:
            if (
                c.execute(
                    "SELECT 1 FROM platform_content_provider.g_provision_attempt WHERE "
                    "incarnation_id=%s AND plan_digest=%s",
                    (inc.id, plan_digest(plan)),
                ).fetchone()
                is None
            ):
                raise BrokerError("content_provider_denied")
        return self.retain(binding)
