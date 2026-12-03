import json
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from hashlib import sha256
from uuid import UUID, uuid4

from psycopg.types.json import Jsonb

from agent_platform_api.business.domain import Definition
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.persistence.connection import platform_connection

from .domain import ExecutionError, ProviderAdmission, ProviderClaim, ProviderCompletion


def _encoded(record: Definition) -> tuple[Jsonb, str, str]:
    payload = record.model_dump(mode="json")
    if isinstance(record, ProviderClaim) and payload.get("requested_by") is None:
        # Rows written before A9 have no requester key; keep their digest stable.
        payload.pop("requested_by")
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return Jsonb(payload), canonical, sha256(canonical.encode()).hexdigest()


def _read[Record: Definition](row: tuple[object, ...] | None, model: type[Record]) -> Record | None:
    if row is None:
        return None
    record = model.model_validate(row[0])
    if _encoded(record)[2] != row[1]:
        raise ExecutionError("provider_integrity_conflict")
    return record


class ProviderExecutionRepository:
    """No networking or secret resolution. A successful new claim is consumed permanently."""

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def admission(self, identity: UUID) -> ProviderAdmission | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT payload,digest FROM platform_provider_execution.admission WHERE id=%s",
                (identity,),
            ).fetchone()
        return _read(row, ProviderAdmission)

    def revoked(self, identity: UUID) -> bool:
        with platform_connection(self.dsn) as connection:
            return (
                connection.execute(
                    "SELECT 1 FROM platform_provider_execution.revocation WHERE admission_id=%s",
                    (identity,),
                ).fetchone()
                is not None
            )

    def admit(self, admission: ProviderAdmission) -> None:
        value = ProviderAdmission.model_validate(admission.model_dump())
        configuration = value.configuration
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_provider_execution.admission "
                "(id,owner_id,registry_id,registry_revision,generation,policy_id,policy_revision,"
                "budget_id,budget_version,total_minor_units,attempt_limit,created_at,expires_at,"
                "trace_id,payload,canonical,digest,evidence_canonical,evidence_digest) VALUES ("
                + ",".join(["%s"] * 19)
                + ")",
                (
                    value.id,
                    value.owner_id,
                    value.registry_id,
                    value.registry_revision,
                    value.credential_generation,
                    value.policy_id,
                    value.policy_revision,
                    configuration.budget_reference.resource_id,
                    configuration.budget_reference.version,
                    value.total_minor_units,
                    value.attempt_limit,
                    value.created_at,
                    value.expires_at,
                    value.trace_id,
                    *_encoded(value),
                    json.dumps(
                        configuration.evidence.model_dump(mode="json"),
                        sort_keys=True,
                        separators=(",", ":"),
                        ensure_ascii=False,
                    ),
                    snapshot_hash(configuration.evidence.model_dump(mode="json")),
                ),
            )
            self._event(
                value.id, None, "admitted", value.owner_id, value.trace_id, value.created_at
            )

    def revoke(self, admission: ProviderAdmission, trace: UUID, at: datetime) -> None:
        with platform_connection(self.dsn) as connection:
            if self.revoked(admission.id):
                return
            connection.execute(
                "INSERT INTO platform_provider_execution.revocation "
                "(admission_id,owner_id,trace_id,revoked_at) VALUES (%s,%s,%s,%s)",
                (admission.id, admission.owner_id, trace, at),
            )
            self._event(admission.id, None, "revoked", admission.owner_id, trace, at)

    def claim(self, identity: UUID) -> ProviderClaim | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT payload,digest FROM platform_provider_execution.claim WHERE id=%s",
                (identity,),
            ).fetchone()
        return _read(row, ProviderClaim)

    def reserve(self, claim: ProviderClaim) -> bool:
        """True only for this insertion; false never grants another transport attempt."""
        value = ProviderClaim.model_validate(claim.model_dump())
        with platform_connection(self.dsn) as connection:
            existing = self.claim(value.id)
            if existing:
                ignored = {"created_at", "trace_id"}
                if existing.model_dump(exclude=ignored) != value.model_dump(exclude=ignored):
                    raise ExecutionError("provider_claim_conflict")
                return False
            connection.execute(
                "INSERT INTO platform_provider_execution.claim "
                "(id,admission_id,owner_id,requested_by,source,source_id,business_id,context_hash,"
                "evidence_hash,reserved_minor_units,created_at,trace_id,payload,canonical,digest) "
                "VALUES (" + ",".join(["%s"] * 15) + ")",
                (
                    value.id,
                    value.admission_id,
                    value.owner_id,
                    value.requested_by,
                    value.source,
                    value.source_id,
                    value.business_id,
                    value.context_hash,
                    value.evidence_hash,
                    value.reserved_minor_units,
                    value.created_at,
                    value.trace_id,
                    *_encoded(value),
                ),
            )
            self._event(
                value.admission_id,
                value.id,
                "reserved",
                value.owner_id,
                value.trace_id,
                value.created_at,
            )
        return True

    def completion(self, identity: UUID) -> ProviderCompletion | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT payload,digest FROM platform_provider_execution.completion "
                "WHERE claim_id=%s",
                (identity,),
            ).fetchone()
        return _read(row, ProviderCompletion)

    def complete(self, completion: ProviderCompletion) -> None:
        value = ProviderCompletion.model_validate(completion.model_dump())
        with platform_connection(self.dsn) as connection:
            claim = self.claim(value.claim_id)
            if claim is None:
                raise ExecutionError("provider_claim_unavailable")
            existing = self.completion(value.claim_id)
            if existing:
                if existing != value:
                    raise ExecutionError("provider_completion_conflict")
                return
            connection.execute(
                "INSERT INTO platform_provider_execution.completion "
                "(claim_id,status,evidence_kind,cost_minor_units,input_tokens,output_tokens,output_hash,"
                "completed_at,trace_id,payload,canonical,digest) VALUES ("
                + ",".join(["%s"] * 12)
                + ")",
                (
                    value.claim_id,
                    value.status,
                    value.evidence_kind,
                    value.cost_minor_units,
                    value.input_tokens,
                    value.output_tokens,
                    value.output_hash,
                    value.completed_at,
                    value.trace_id,
                    *_encoded(value),
                ),
            )
            self._event(
                claim.admission_id,
                claim.id,
                "completed",
                claim.owner_id,
                value.trace_id,
                value.completed_at,
            )

    def workload_current(self, claim: ProviderClaim, admission: ProviderAdmission) -> bool:
        with platform_connection(self.dsn) as connection:
            if claim.source == "connection_test":
                row = connection.execute(
                    "SELECT 1 FROM platform_model_credentials.connection_test WHERE id=%s "
                    "AND owner_id=%s AND registry_id=%s AND registry_revision=%s AND generation=%s "
                    "AND status='unknown' AND attempt_count=1 AND completed_at IS NULL",
                    (
                        claim.source_id,
                        claim.owner_id,
                        admission.registry_id,
                        admission.registry_revision,
                        admission.credential_generation,
                    ),
                ).fetchone()
            elif claim.source == "routing_case_generation":
                row = connection.execute(
                    "SELECT 1 FROM platform_agent.routing_case_generations g "
                    "WHERE g.id=%s AND g.actor_id=%s AND NOT EXISTS ("
                    "SELECT 1 FROM platform_agent.routing_case_results r "
                    "WHERE r.generation_id=g.id)",
                    (claim.source_id, claim.requested_by),
                ).fetchone()
            elif claim.source == "routing_failure_diagnosis":
                row = connection.execute(
                    "SELECT 1 FROM platform_agent.failure_diagnoses g "
                    "WHERE g.id=%s AND g.actor_id=%s AND NOT EXISTS ("
                    "SELECT 1 FROM platform_agent.failure_diagnosis_results r "
                    "WHERE r.diagnosis_id=g.id)",
                    (claim.source_id, claim.requested_by),
                ).fetchone()
            elif claim.source == "process_analytics_model":
                row = connection.execute(
                    "SELECT 1 FROM platform_process_analytics.model_call g "
                    "WHERE g.id=%s AND g.actor_id=%s AND NOT EXISTS ("
                    "SELECT 1 FROM platform_process_analytics.model_call_result r "
                    "WHERE r.call_id=g.id)",
                    (claim.source_id, claim.requested_by),
                ).fetchone()
            elif claim.source == "dataqa_model":
                row = connection.execute(
                    "SELECT 1 FROM platform_dataqa.model_call g "
                    "WHERE g.id=%s AND g.actor_id=%s AND NOT EXISTS ("
                    "SELECT 1 FROM platform_dataqa.model_call_result r "
                    "WHERE r.call_id=g.id)",
                    (claim.source_id, claim.requested_by),
                ).fetchone()
            elif claim.source == "dataset_analysis":
                row = connection.execute(
                    "SELECT 1 FROM platform_dataset.analysis_call g "
                    "WHERE g.id=%s AND g.actor_id=%s AND NOT EXISTS ("
                    "SELECT 1 FROM platform_dataset.analysis_call_result r "
                    "WHERE r.call_id=g.id)",
                    (claim.source_id, claim.requested_by),
                ).fetchone()
            elif claim.source == "agent_instruction_repair":
                row = connection.execute(
                    "SELECT 1 FROM platform_agent.instruction_repairs g "
                    "WHERE g.id=%s AND g.actor_id=%s AND NOT EXISTS ("
                    "SELECT 1 FROM platform_agent.instruction_repair_results r "
                    "WHERE r.repair_id=g.id)",
                    (claim.source_id, claim.requested_by),
                ).fetchone()
            elif claim.source == "agent_session_step":
                row = connection.execute(
                    "SELECT 1 FROM platform_conversation.session_steps s "
                    "JOIN platform_conversation.session_runs r ON r.id=s.run_id "
                    "JOIN platform_conversation.turns t ON t.id=r.turn_id "
                    "JOIN platform_agent.versions v ON v.id=r.agent_version_id "
                    "WHERE s.id=%s AND t.status='routing' AND t.revision=r.turn_revision "
                    "AND NOT EXISTS (SELECT 1 FROM platform_conversation.session_run_endings x "
                    "WHERE x.run_id=r.id) "
                    "AND v.payload->'configuration'->'model_policy'="
                    "jsonb_build_object('resource_id',%s::text,'version',%s::text)",
                    (claim.source_id, str(admission.policy_id), str(admission.policy_revision)),
                ).fetchone()
            elif claim.source == "agent_intent":
                row = connection.execute(
                    "SELECT 1 FROM platform_conversation.routing_claims r "
                    "JOIN platform_conversation.turns t ON t.id=r.turn_id "
                    "JOIN platform_agent.versions v ON v.id=r.agent_version_id "
                    "WHERE r.id=%s AND t.status='routing' AND t.revision=r.turn_revision "
                    "AND r.payload->>'evidence_kind'='real_provider' "
                    "AND v.payload->'configuration'->'model_policy'="
                    "jsonb_build_object('resource_id',%s::text,'version',%s::text)",
                    (
                        claim.source_id,
                        str(admission.policy_id),
                        str(admission.policy_revision),
                    ),
                ).fetchone()
            else:
                row = connection.execute(
                    "SELECT 1 FROM platform_business.analyst_turns t "
                    "JOIN platform_business.analyst_conversations c ON c.id=t.conversation_id "
                    "JOIN platform_business.drafts d ON d.business_id=t.business_id "
                    "WHERE t.payload->'job'->>'id'=%s AND t.owner_id=%s AND t.business_id=%s "
                    "AND t.business_revision=%s AND d.revision=t.business_revision "
                    "AND t.status='generating' AND c.status='active' "
                    "AND c.revision=(t.payload->'request'->>"
                    "'expected_conversation_revision')::bigint "
                    "AND t.payload->'job'->>'context_hash'=%s",
                    (
                        str(claim.source_id),
                        claim.requested_by or claim.owner_id,
                        admission.business_id,
                        admission.business_revision,
                        claim.context_hash,
                    ),
                ).fetchone()
        return row is not None

    def usage(self, admission_id: UUID) -> tuple[int, int]:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT count(*),coalesce(sum(CASE WHEN f.status='passed' THEN f.cost_minor_units "
                "ELSE c.reserved_minor_units END),0) FROM platform_provider_execution.claim c "
                "LEFT JOIN platform_provider_execution.completion f ON f.claim_id=c.id "
                "WHERE c.admission_id=%s",
                (admission_id,),
            ).fetchone()
        assert row is not None
        return int(row[0]), int(row[1])

    def _event(
        self,
        admission: UUID,
        claim: UUID | None,
        operation: str,
        owner: UUID,
        trace: UUID,
        at: datetime,
    ) -> None:
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_provider_execution.outbox "
                "(id,admission_id,claim_id,operation,owner_id,trace_id,occurred_at) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (uuid4(), admission, claim, operation, owner, trace, at),
            )
