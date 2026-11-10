"""No queue scanner: dispatch only an explicitly confirmed, newly accepted test."""

from collections.abc import Callable
from contextvars import Context
from threading import Lock, Thread
from uuid import UUID, uuid4

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import Subject
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.model_credentials.domain import (
    ConnectionTest,
    CredentialError,
    RequestConnectionTest,
)
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_governance.domain import PolicyConfiguration
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)

from .domain import ProviderAdmission
from .probe_confirmation import (
    ConfirmConnectionProbe,
    ConnectionProbeOffer,
    ConnectionProbePolicy,
    confirmed_admission,
    make_offer,
)
from .repository import ProviderExecutionRepository
from .service import ProviderExecutionService
from .transport import ClaimExecutionTransport, ExecutionTransport


class ManualConnectionProbe:
    def __init__(
        self,
        dsn: str,
        credentials: ModelCredentialService,
        access: AccessApplication,
        policy: Callable[[], ConnectionProbePolicy | None],
        transport: ExecutionTransport | ClaimExecutionTransport,
    ) -> None:
        self.dsn, self.credentials, self.access = dsn, credentials, access
        self.policy, self.transport = policy, transport
        self.metadata = PostgresModelGovernanceRepository(dsn)
        self.repository = ProviderExecutionRepository(dsn)
        self.slot = Lock()
        self.closed = False
        self.thread: Thread | None = None

    def _admission(
        self,
        policy: ConnectionProbePolicy,
        offer: ConnectionProbeOffer,
        command: ConfirmConnectionProbe,
        *,
        identity: UUID,
        owner: UUID,
        trace: UUID,
    ) -> ProviderAdmission:
        return confirmed_admission(
            policy, offer, command, identity=identity, owner=owner, trace=trace
        )

    def _execution(self) -> tuple[ModelCredentialService, ProviderExecutionService]:
        # Per-request selection cannot overwrite another request's credential mappings.
        credentials = ModelCredentialService(
            self.credentials.repository, self.credentials.authority, self.credentials.store
        )
        execution = ProviderExecutionService(
            self.repository,
            credentials,
            self.access,
            self.metadata,
            PostgresEgressRepository(self.dsn),
            transport=self.transport,
        )
        return credentials, execution

    def offer(self, registry: UUID, actor: Subject, trace: UUID) -> ConnectionProbeOffer:
        with self.credentials.repository.transaction():
            record, binding = self.credentials._current(registry)
            self.credentials._require(
                actor, registry, binding.owner_id if binding else None, trace, operation="test"
            )
            policy = self.policy()
            if self.closed or policy is None or binding is None:
                raise CredentialError("connection_test_unconfigured")
            self.credentials.use_binding(
                registry, record.revision, binding.generation, actor, trace, connection_test=True
            )
            # Do not invent a policy or silently widen an existing binding.
            matches = []
            identities = self.metadata.ids("policy", 101, 0)
            if len(identities) > 100:
                raise CredentialError("connection_test_unconfigured")
            for identity in identities:
                candidate = self.metadata.get("policy", identity)
                config = candidate.configuration
                if (
                    isinstance(config, PolicyConfiguration)
                    and config.scope == "platform"
                    and config.pool == "platform_ai"
                    and (ref := config.bindings.get("business_modeling")) is not None
                    and ref.resource_id == registry
                    and ref.version == str(record.revision)
                ):
                    matches.append(candidate)
            if len(matches) != 1:
                raise CredentialError("connection_test_unconfigured")
            offer = make_offer(policy, record, binding, matches[0])
            command = ConfirmConnectionProbe(
                expected_revision=record.revision,
                credential_generation=binding.generation,
                idempotency_key=uuid4(),
                confirmed=True,
                offer_hash=snapshot_hash(offer.model_dump(mode="json")),
            )
            admission = self._admission(
                policy, offer, command, identity=uuid4(), owner=binding.owner_id, trace=trace
            )
            _, execution = self._execution()
            execution.admitted_ids = frozenset({admission.id})
            # Current model/policy read and mandatory egress checks; no key resolution or I/O.
            execution._current(admission, actor, trace, "connection_test", None)
            self._capacity(policy)
            return offer

    def _capacity(self, policy: ConnectionProbePolicy) -> None:
        # Reserve the full admission ceiling, including unexecuted/unknown/failed requests.
        # The shared security latch serializes this check with the new admission insert.
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT count(*),coalesce(sum(total_minor_units),0) "
                "FROM platform_provider_execution.admission WHERE budget_id=%s",
                (policy.budget.resource_id,),
            ).fetchone()
        if (
            row is None
            or int(row[0]) >= policy.attempt_limit
            or (int(row[1]) + policy.max_cost_minor_units > policy.total_minor_units)
        ):
            raise CredentialError("connection_test_capacity_exceeded")

    def confirm(
        self, registry: UUID, command: ConfirmConnectionProbe, actor: Subject, trace: UUID
    ) -> ConnectionTest:
        if not self.slot.acquire(blocking=False):
            raise CredentialError("connection_test_capacity_exceeded")
        handed_off = False
        try:
            with self.credentials.repository.transaction():
                # Replays only read the original receipt; never enqueue another dispatch.
                record, binding = self.credentials._current(registry)
                self.credentials._require(
                    actor, registry, binding.owner_id if binding else None, trace, operation="test"
                )
                from .configured_model import connection_policy_for

                selected_policy = connection_policy_for(self.policy(), record)
                custodian = binding.owner_id if binding else actor.id
                previous = self.credentials.repository.command(custodian, command.idempotency_key)
                if previous:
                    if (
                        previous.operation != "test"
                        or previous.registry_id != registry
                        or previous.expected_revision != command.expected_revision
                        or previous.generation != command.credential_generation
                        or previous.test_id is None
                    ):
                        raise CredentialError("credential_idempotency_conflict")
                    return self.credentials.get_test(registry, previous.test_id, actor, trace)
                offer = self.offer(registry, actor, trace)
                policy = selected_policy
                if policy is None:
                    raise CredentialError("connection_test_unconfigured")
                admission = self._admission(
                    policy,
                    offer,
                    command,
                    identity=uuid4(),
                    owner=binding.owner_id if binding else actor.id,
                    trace=trace,
                )
                credentials, execution = self._execution()
                execution.admitted_ids = frozenset({admission.id})
                expected_policy = offer.operator_policy_hash

                def eligible(_registry: UUID, _admission: UUID) -> bool:
                    current = connection_policy_for(self.policy(), record)
                    return (
                        not self.closed
                        and current is not None
                        and snapshot_hash(current.model_dump(mode="json")) == expected_policy
                        and _registry == registry
                        and _admission == admission.id
                    )

                credentials.configure_provider(
                    execution, {registry: admission.id}, eligibility=eligible
                )
                self.repository.admit(admission)
                accepted = credentials.accept_test(
                    registry,
                    RequestConnectionTest(
                        expected_revision=command.expected_revision,
                        credential_generation=command.credential_generation,
                        idempotency_key=command.idempotency_key,
                    ),
                    actor,
                    trace,
                )

                def dispatch() -> None:
                    try:
                        # Fresh thread/context. Its first DB read waits for the HTTP security
                        # transaction to commit. A rolled-back test cannot be dispatched.
                        credentials.run_once(accepted.id, trace)
                    except Exception:
                        # Do not log request/credential/provider material or retry an unknown.
                        pass
                    finally:
                        self.slot.release()

                self.thread = Thread(
                    target=lambda: Context().run(dispatch),
                    name="confirmed-model-probe",
                    daemon=True,
                )
                self.thread.start()
                handed_off = True
                return accepted
        finally:
            if not handed_off:
                self.slot.release()

    def close(self) -> None:
        self.closed = True
        if self.thread is not None:
            self.thread.join()
