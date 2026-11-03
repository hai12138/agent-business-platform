"""One durable child claim, one possible provider send, current-authorized read-only replay."""

import secrets
from datetime import timedelta
from typing import Literal
from uuid import UUID, uuid4

from pydantic import SecretStr

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.configuration import ExactConfigurationReference as Reference
from agent_platform_api.persistence.connection import require_standalone_dispatch

from . import codec
from .domain import (
    Admission,
    BrokerError,
    Completion,
    InternalWorkloadLease,
    IssuedLease,
    Lease,
    Reservation,
    WorkloadContext,
    sha,
)
from .ports import CurrentAuthority, EmbeddingTransport, Ledger, Phase, SecretResolver


class ContentProviderBroker:
    def __init__(
        self,
        repository: Ledger,
        *,
        authority: CurrentAuthority | None = None,
        credentials: SecretResolver | None = None,
        transport: EmbeddingTransport | None = None,
    ) -> None:
        self.repository = repository
        self.authority = authority
        self.credentials = credentials
        self.transport = transport

    def _require(self, admission: Admission, actor: Subject, trace: UUID, phase: Phase) -> None:
        now = self.repository.now()
        if actor.kind is not SubjectKind.HUMAN or actor.id != admission.context.actor_id:
            raise BrokerError("content_provider_denied")
        if not admission.issued_at <= now < admission.expires_at:
            raise BrokerError("content_provider_expired")
        if self.authority is None:
            raise BrokerError()
        self.authority.require(admission, actor, trace, phase=phase)

    def admit(self, admission: Admission, actor: Subject, trace_id: UUID) -> Admission:
        """Trusted issuer only; no public route can create policy, admission or a lease."""
        admission = Admission.model_validate(admission.model_dump())
        with self.repository.transaction():
            self._require(admission, actor, trace_id, "admit")
            self.repository.save_policy(admission.policy, trace_id)
            self.repository.save_admission(admission, trace_id)
        return admission

    def current(self, context: WorkloadContext, *, subject: Subject, trace_id: UUID) -> Admission:
        with self.repository.transaction():
            result = self.repository.current_admission(context)
            self._require(result, subject, trace_id, "read")
            return result

    def completed(
        self, context: WorkloadContext, *, subject: Subject, trace_id: UUID
    ) -> tuple[Completion, ...]:
        with self.repository.transaction():
            admission = self.current(context, subject=subject, trace_id=trace_id)
            reservations = self.repository.reservations(admission.id)
            results = tuple(self.repository.completion(r.id) for r in reservations)
            expected = {e.digest for e in admission.envelopes}
            actual = {r.envelope_digest for r in reservations}
            if (
                actual != expected
                or len(actual) != len(reservations)
                or not results
                or any(r is None or r.disposition != "succeeded" for r in results)
            ):
                raise BrokerError("content_provider_unknown")
            return tuple(r for r in results if r is not None)

    def completion_evidence(
        self, context: WorkloadContext, *, subject: Subject, trace_id: UUID
    ) -> tuple[Reference, ...]:
        """The default /1 reader retains all original completion-expiry checks."""
        return tuple(
            value.reference()
            for value in self.completed(context, subject=subject, trace_id=trace_id)
        )

    def issue_lease(
        self, admission_id: UUID, actor: Subject, trace_id: UUID, *, seconds: int = 300
    ) -> IssuedLease:
        if type(seconds) is not int or not 1 <= seconds <= 300:
            raise BrokerError("content_provider_invalid_request")
        with self.repository.transaction():
            admission = self.repository.admission(admission_id)
            if admission.profile != "content-embedding-broker/1":
                raise BrokerError("content_provider_denied")
            self._require(admission, actor, trace_id, "admit")
            now = self.repository.now()
            token = secrets.token_urlsafe(32)
            lease = Lease(
                id=uuid4(),
                admission_id=admission_id,
                token_digest=sha(token.encode()),
                issued_at=now,
                expires_at=min(admission.expires_at, now + timedelta(seconds=seconds)),
            )
            self.repository.save_lease(lease, trace_id)
            return IssuedLease(lease=lease, credential=SecretStr(token))

    def _scope(
        self, token: SecretStr | InternalWorkloadLease, engine: UUID, trace: UUID, phase: Phase
    ) -> tuple[Lease, Admission, Subject]:
        internal = isinstance(token, InternalWorkloadLease)
        if isinstance(token, InternalWorkloadLease):
            lease = self.repository.lease(token.lease.token_digest)
            if lease != token.lease:
                raise BrokerError("content_provider_denied")
        else:
            value = token.get_secret_value()
            if len(value) != 43 or any(
                c not in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_"
                for c in value
            ):
                raise BrokerError("content_provider_denied")
            lease = self.repository.lease(sha(value.encode()))
        admission = self.repository.admission(lease.admission_id)
        if internal != (admission.profile == "content-embedding-broker/2"):
            raise BrokerError("content_provider_denied")
        actor = Subject(admission.context.actor_id, SubjectKind.HUMAN)
        self._require(admission, actor, trace, phase)
        if (
            admission.engine_instance != engine
            or self.repository.revoked(lease.id)
            or not lease.issued_at <= self.repository.now() < lease.expires_at
        ):
            raise BrokerError("content_provider_denied")
        return lease, admission, actor

    def reserve(
        self, token: SecretStr | InternalWorkloadLease, engine: UUID, raw: bytes, trace_id: UUID
    ) -> Reservation:
        with self.repository.transaction():
            lease, admission, _ = self._scope(token, engine, trace_id, "reserve")
            parsed = codec.request(raw, admission)
            prior = self.repository.reservation(lease.id, parsed.digest)
            if prior is not None:
                return prior
            entries = self.repository.reservations(admission.id)
            if any(
                (c := self.repository.completion(r.id)) is not None
                and c.usage is not None
                and (c.usage.total_tokens > r.max_tokens or c.usage.cost_minor > r.max_cost_minor)
                for r in entries
            ):
                raise BrokerError("content_provider_budget_exhausted")
            held = tuple(
                r
                for r in entries
                if not (
                    (c := self.repository.completion(r.id)) is not None
                    and c.disposition == "cancelled"
                )
            )
            policy, envelope = admission.policy, parsed.envelope
            cost = policy.cost(envelope.max_tokens)
            if (
                len(entries) >= policy.max_requests
                or sum(r.max_tokens for r in held) + envelope.max_tokens > policy.max_tokens
                or sum(r.max_cost_minor for r in held) + cost > policy.max_cost_minor
                or sum(r.input_bytes for r in held) + envelope.input_bytes > policy.max_input_bytes
            ):
                raise BrokerError("content_provider_budget_exhausted")
            result = Reservation(
                id=uuid4(),
                lease_id=lease.id,
                admission_id=admission.id,
                request_digest=parsed.digest,
                envelope_digest=envelope.digest,
                ordinal=len(entries) + 1,
                max_tokens=envelope.max_tokens,
                max_cost_minor=cost,
                input_bytes=envelope.input_bytes,
                trace_id=trace_id,
            )
            self.repository.save_reservation(result)
            return result

    def cancel(
        self, token: SecretStr | InternalWorkloadLease, engine: UUID, trace_id: UUID
    ) -> None:
        with self.repository.transaction():
            lease, admission, _ = self._scope(token, engine, trace_id, "read")
            self.repository.revoke(lease.id, trace_id)
            for reservation in self.repository.reservations(admission.id):
                if reservation.lease_id != lease.id or self.repository.completion(reservation.id):
                    continue
                outcome: Literal["unknown", "cancelled"] = (
                    "unknown" if self.repository.claimed(reservation.id) else "cancelled"
                )
                self.repository.complete(
                    Completion(
                        reservation_id=reservation.id, disposition=outcome, trace_id=trace_id
                    )
                )

    def execute(
        self, token: SecretStr | InternalWorkloadLease, engine: UUID, raw: bytes, trace_id: UUID
    ) -> bytes:
        require_standalone_dispatch()
        # A missing dependency must fail before creating a request/claim or resolving a secret.
        if self.credentials is None or self.transport is None or self.authority is None:
            raise BrokerError()
        reservation = self.reserve(token, engine, raw, trace_id)
        with self.repository.transaction():
            _, admission, actor = self._scope(token, engine, trace_id, "dispatch")
            parsed = codec.request(raw, admission)
            prior = self.repository.completion(reservation.id)
            if prior is not None:
                if prior.disposition == "succeeded" and prior.response is not None:
                    return prior.response
                raise BrokerError("content_provider_unknown")
            fresh = self.repository.claim(reservation.id, trace_id)
        # The transaction has committed. A competing/restarted caller never sends.
        if not fresh:
            raise BrokerError("content_provider_unknown")
        measured: codec.EmbeddingResponse | None = None
        try:
            with self.repository.transaction():
                self._scope(token, engine, trace_id, "dispatch")
                secret = self.credentials.resolve(admission, actor, trace_id)
            require_standalone_dispatch()

            def before_send() -> float:
                with self.repository.transaction():
                    current_lease, current_admission, _ = self._scope(
                        token, engine, trace_id, "dispatch"
                    )
                    return (
                        min(current_lease.expires_at, current_admission.expires_at)
                        - self.repository.now()
                    ).total_seconds()

            received = self.transport.send(
                admission, parsed.upstream, secret, before_send=before_send
            )
            # An upstream may echo Authorization in an otherwise valid request-id field.
            # Reject both raw and JSON-escaped echoes before any retained receipt is built.
            if secret.get_secret_value().encode("utf-8") in received:
                raise BrokerError("content_provider_invalid_response")
            measured = codec.response(received, admission, parsed.envelope.items)
            if (
                measured.usage.provider_request_id is not None
                and secret.get_secret_value() in measured.usage.provider_request_id
            ):
                raise BrokerError("content_provider_invalid_response")
        except Exception:
            # No exception, even a local pre-send error after a committed claim, proves no effect.
            with self.repository.transaction():
                if self.repository.completion(reservation.id) is None:
                    self.repository.complete(
                        Completion(
                            reservation_id=reservation.id, disposition="unknown", trace_id=trace_id
                        )
                    )
            raise BrokerError("content_provider_unknown") from None
        with self.repository.transaction():
            accepted = (
                measured.usage.total_tokens <= reservation.max_tokens
                and measured.usage.cost_minor <= reservation.max_cost_minor
            )
            try:
                self._scope(token, engine, trace_id, "read")
            except Exception:
                accepted = False
            result = Completion(
                reservation_id=reservation.id,
                disposition="succeeded" if accepted else "rejected",
                response_digest=sha(measured.raw),
                usage=measured.usage,
                response=measured.raw if accepted else None,
                trace_id=trace_id,
            )
            prior = self.repository.completion(reservation.id)
            if prior is not None:
                # Keep late measured accounting even after cancellation, but never expose vectors.
                self.repository.reconcile(
                    result.model_copy(update={"disposition": "rejected", "response": None})
                )
                accepted = False
            else:
                self.repository.complete(result)
        if not accepted:
            raise BrokerError("content_provider_denied")
        return measured.raw
