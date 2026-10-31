"""Platform-owned immutable child facts. Construction performs no DDL or connection."""

from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from typing import Any
from uuid import UUID

from psycopg.types.json import Jsonb

from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.content_repository import PostgresContentRepository

from .domain import (
    Admission,
    BrokerError,
    BudgetPolicy,
    Completion,
    Lease,
    Reservation,
    Usage,
    WorkloadContext,
    canonical,
    sha,
)


class PostgresContentProviderLedger:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.content = PostgresContentRepository(dsn)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def now(self) -> datetime:
        with platform_connection(self.dsn) as c:
            row = c.execute("SELECT clock_timestamp()").fetchone()
        if row is None or not isinstance(row[0], datetime):
            raise BrokerError()
        return row[0]

    def _event(self, operation: str, admission: Admission, trace: UUID) -> UUID:
        return self.content.event(
            "content_provider." + operation,
            admission.context.asset_id,
            admission.context.actor_id,
            trace,
        )

    def save_policy(self, policy: BudgetPolicy, trace_id: UUID) -> None:
        payload = policy.model_dump(mode="json")
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content_provider.policy WHERE id=%s AND revision=%s",
                (policy.id, policy.revision),
            ).fetchone()
            if row is not None:
                if row[0] != payload:
                    raise BrokerError("content_provider_conflict")
                return
            event = self.content.event(
                "content_provider.policy", policy.asset_id, policy.owner_id, trace_id
            )
            c.execute(
                "INSERT INTO platform_content_provider.policy "
                "(id,revision,owner_id,generation_id,payload,event_id) VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    policy.id,
                    policy.revision,
                    policy.owner_id,
                    policy.generation_id,
                    Jsonb(payload),
                    event,
                ),
            )

    def save_admission(self, admission: Admission, trace_id: UUID) -> None:
        payload = admission.model_dump(mode="json")
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content_provider.admission WHERE id=%s",
                (admission.id,),
            ).fetchone()
            if row is not None:
                if row[0] != payload:
                    raise BrokerError("content_provider_conflict")
                return
            event = self._event("admission", admission, trace_id)
            c.execute(
                "INSERT INTO platform_content_provider.admission "
                "(id,policy_id,policy_revision,actor_id,generation_id,context_digest,"
                "engine_instance,engine_model_handle,payload,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    admission.id,
                    admission.policy.id,
                    admission.policy.revision,
                    admission.context.actor_id,
                    admission.context.generation_id,
                    sha(canonical(admission.context.model_dump(mode="json"))),
                    admission.engine_instance,
                    admission.engine_model_handle,
                    Jsonb(payload),
                    event,
                ),
            )

    def admission(self, identity: UUID) -> Admission:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT payload FROM platform_content_provider.admission WHERE id=%s FOR UPDATE",
                (identity,),
            ).fetchone()
        if row is None:
            raise BrokerError()
        return Admission.model_validate(row[0])

    def current_admission(self, context: WorkloadContext) -> Admission:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT id FROM platform_content_provider.admission "
                "WHERE context_digest=%s FOR UPDATE",
                (sha(canonical(context.model_dump(mode="json"))),),
            ).fetchone()
            if row is None:
                raise BrokerError()
            value = self.admission(row[0])
            if value.context != context:
                raise BrokerError("content_provider_conflict")
            return value

    def save_lease(self, lease: Lease, trace_id: UUID) -> None:
        with platform_connection(self.dsn) as c:
            admission = self.admission(lease.admission_id)
            event = self._event("lease", admission, trace_id)
            c.execute(
                "INSERT INTO platform_content_provider.lease "
                "(id,admission_id,token_digest,issued_at,expires_at,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s)",
                (
                    lease.id,
                    lease.admission_id,
                    lease.token_digest,
                    lease.issued_at,
                    lease.expires_at,
                    event,
                ),
            )

    def lease(self, token_digest: str) -> Lease:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT id,admission_id,token_digest,issued_at,expires_at "
                "FROM platform_content_provider.lease WHERE token_digest=%s",
                (token_digest,),
            ).fetchone()
        if row is None:
            raise BrokerError("content_provider_denied")
        return Lease(
            id=row[0], admission_id=row[1], token_digest=row[2], issued_at=row[3], expires_at=row[4]
        )

    def revoked(self, lease_id: UUID) -> bool:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT 1 FROM platform_content_provider.revocation WHERE lease_id=%s", (lease_id,)
            ).fetchone()
        return row is not None

    def revoke(self, lease_id: UUID, trace_id: UUID) -> None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT admission_id FROM platform_content_provider.lease WHERE id=%s", (lease_id,)
            ).fetchone()
            if row is None:
                raise BrokerError()
            admission = self.admission(row[0])
            if self.revoked(lease_id):
                return
            event = self._event("lease_revoked", admission, trace_id)
            c.execute(
                "INSERT INTO platform_content_provider.revocation(lease_id,event_id) "
                "VALUES (%s,%s)",
                (lease_id, event),
            )

    @staticmethod
    def _reservation(row: tuple[Any, ...]) -> Reservation:
        return Reservation(
            id=row[0],
            lease_id=row[1],
            admission_id=row[2],
            request_digest=row[3],
            envelope_digest=row[4],
            ordinal=row[5],
            max_tokens=row[6],
            max_cost_minor=row[7],
            input_bytes=row[8],
            trace_id=row[9],
        )

    def reservation(self, lease_id: UUID, request_digest: str) -> Reservation | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT id,lease_id,admission_id,request_digest,envelope_digest,ordinal,"
                "max_tokens,max_cost_minor,input_bytes,trace_id "
                "FROM platform_content_provider.reservation "
                "WHERE lease_id=%s AND request_digest=%s",
                (lease_id, request_digest),
            ).fetchone()
        return self._reservation(row) if row is not None else None

    def reservations(self, admission_id: UUID) -> tuple[Reservation, ...]:
        with platform_connection(self.dsn) as c:
            self.admission(admission_id)  # Cross-process budget and cancellation serialization.
            rows = c.execute(
                "SELECT id,lease_id,admission_id,request_digest,envelope_digest,ordinal,"
                "max_tokens,max_cost_minor,input_bytes,trace_id "
                "FROM platform_content_provider.reservation "
                "WHERE admission_id=%s ORDER BY ordinal",
                (admission_id,),
            ).fetchall()
        return tuple(self._reservation(r) for r in rows)

    def save_reservation(self, reservation: Reservation) -> None:
        r = reservation
        with platform_connection(self.dsn) as c:
            event = self._event("reserved", self.admission(r.admission_id), r.trace_id)
            c.execute(
                "INSERT INTO platform_content_provider.reservation "
                "(id,lease_id,admission_id,request_digest,envelope_digest,ordinal,max_tokens,"
                "max_cost_minor,input_bytes,trace_id,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    r.id,
                    r.lease_id,
                    r.admission_id,
                    r.request_digest,
                    r.envelope_digest,
                    r.ordinal,
                    r.max_tokens,
                    r.max_cost_minor,
                    r.input_bytes,
                    r.trace_id,
                    event,
                ),
            )

    def claimed(self, reservation_id: UUID) -> bool:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT 1 FROM platform_content_provider.dispatch WHERE reservation_id=%s",
                (reservation_id,),
            ).fetchone()
        return row is not None

    def _parent(self, reservation_id: UUID) -> Admission:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT admission_id FROM platform_content_provider.reservation WHERE id=%s",
                (reservation_id,),
            ).fetchone()
            if row is None:
                raise BrokerError()
            return self.admission(row[0])

    def claim(self, reservation_id: UUID, trace_id: UUID) -> bool:
        with platform_connection(self.dsn) as c:
            admission = self._parent(reservation_id)
            if self.claimed(reservation_id):
                return False
            event = self._event("dispatch_claimed", admission, trace_id)
            c.execute(
                "INSERT INTO platform_content_provider.dispatch(reservation_id,trace_id,event_id) "
                "VALUES (%s,%s,%s)",
                (reservation_id, trace_id, event),
            )
            return True

    def completion(self, reservation_id: UUID) -> Completion | None:
        with platform_connection(self.dsn) as c:
            row = c.execute(
                "SELECT disposition,response_digest,usage,response,trace_id "
                "FROM platform_content_provider.completion WHERE reservation_id=%s",
                (reservation_id,),
            ).fetchone()
        if row is None:
            return None
        return Completion(
            reservation_id=reservation_id,
            disposition=row[0],
            response_digest=row[1],
            usage=Usage.model_validate(row[2]) if row[2] is not None else None,
            response=bytes(row[3]) if row[3] is not None else None,
            trace_id=row[4],
        )

    def complete(self, completion: Completion) -> None:
        r = completion
        with platform_connection(self.dsn) as c:
            admission = self._parent(r.reservation_id)
            prior = self.completion(r.reservation_id)
            if prior is not None:
                if prior != r:
                    raise BrokerError("content_provider_conflict")
                return
            event = self._event("completion", admission, r.trace_id)
            c.execute(
                "INSERT INTO platform_content_provider.completion "
                "(reservation_id,disposition,response_digest,usage,response,trace_id,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (
                    r.reservation_id,
                    r.disposition,
                    r.response_digest,
                    Jsonb(r.usage.model_dump(mode="json")) if r.usage else None,
                    r.response,
                    r.trace_id,
                    event,
                ),
            )

    def reconcile(self, completion: Completion) -> None:
        r = completion
        if r.disposition != "rejected" or r.usage is None or r.response is not None:
            raise BrokerError("content_provider_conflict")
        with platform_connection(self.dsn) as c:
            admission = self._parent(r.reservation_id)
            event = self._event("late_usage", admission, r.trace_id)
            c.execute(
                "INSERT INTO platform_content_provider.reconciliation "
                "(reservation_id,response_digest,usage,trace_id,event_id) VALUES (%s,%s,%s,%s,%s)",
                (
                    r.reservation_id,
                    r.response_digest,
                    Jsonb(r.usage.model_dump(mode="json")),
                    r.trace_id,
                    event,
                ),
            )
