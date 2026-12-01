"""In-memory persistence fixtures, not PostgreSQL/restart or deployment evidence.

Authorization, credential storage and domain/application services are the actual platform
implementations. No _current override, success-authority stub, database or real secret.
"""

from collections.abc import Callable, Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import RLock
from typing import Literal, TypedDict
from uuid import UUID, uuid4

from pydantic import JsonValue, SecretStr
from test_model_credentials import Repository as CredentialRepository

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystConfirmation,
    AnalystConversation,
    AnalystEvent,
    AnalystMessage,
    AnalystMessageRequest,
    AnalystStart,
    ProviderAnalystContext,
    StoredAnalystTurn,
)
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.analyst.provider_worker import ProviderAnalystWorker
from agent_platform_api.authentication import AuthenticatedExternalIdentity, AuthenticationError
from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    AuthorizationDecision,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.repository import PolicySnapshot
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.domain import (
    Blueprint,
    Business,
    ModelingEvent,
    ResourceKind,
    ResourceReference,
    Revision,
)
from agent_platform_api.business.errors import RevisionConflict
from agent_platform_api.business.proposals import Proposal
from agent_platform_api.business.readiness import DependencyImpact
from agent_platform_api.business.service import ModelingService
from agent_platform_api.business.version import BusinessVersion, snapshot_hash
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.identity.domain import PlatformUser
from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority
from agent_platform_api.model_credentials.domain import (
    ConnectionTest,
    ProvisionCredential,
    RequestConnectionTest,
)
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_credentials.store import MemoryCredentialStore
from agent_platform_api.model_governance.domain import (
    Kind,
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
)
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)
from agent_platform_api.provider_boundary import ProviderOperatorConfiguration
from agent_platform_api.provider_execution.domain import (
    ExecutionError,
    ProviderAdmission,
    ProviderClaim,
    ProviderCompletion,
)
from agent_platform_api.provider_execution.dsh_offline import DshOfflineExecutionTransport
from agent_platform_api.provider_execution.repository import ProviderExecutionRepository
from agent_platform_api.provider_execution.service import ProviderExecutionService
from agent_platform_api.provider_http import ProviderUsageResult

FIXTURE_KEY = "synthetic-dsh-integration-only"
FIXTURE_TOKEN = "dsh-integration-authentication-fixture"
ISSUER = "https://identity.fixture.invalid"


class StateData(TypedDict):
    businesses: dict[UUID, Business]
    revisions: dict[UUID, list[Revision]]
    proposals: dict[UUID, Proposal]
    conversations: dict[UUID, AnalystConversation]
    turns: dict[UUID, StoredAnalystTurn]
    messages: dict[UUID, AnalystMessage]
    confirmations: dict[tuple[UUID, str], AnalystConfirmation]
    admissions: dict[UUID, ProviderAdmission]
    claims: dict[UUID, ProviderClaim]
    completions: dict[UUID, ProviderCompletion]
    revoked: set[UUID]


class MemoryState:
    """One shared transaction boundary for the synthetic persistence repositories."""

    def __init__(self) -> None:
        self.data: StateData = {
            "businesses": {},
            "revisions": {},
            "proposals": {},
            "conversations": {},
            "turns": {},
            "messages": {},
            "confirmations": {},
            "admissions": {},
            "claims": {},
            "completions": {},
            "revoked": set(),
        }
        self.lock = RLock()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.lock:
            saved = deepcopy(self.data)
            try:
                yield
            except BaseException:
                self.data = saved
                raise


class MemoryBusinessRepository:
    def business_tenant(self, business_id):  # type: ignore[no-untyped-def]
        return None

    def __init__(self, state: MemoryState) -> None:
        self.state = state

    def transaction(self) -> AbstractContextManager[None]:
        return self.state.transaction()

    def impact(self, kind: ResourceKind, resource_id: UUID) -> tuple[DependencyImpact, ...]:
        raise NotImplementedError("outside integration fixture scope")

    def list_businesses(self, limit: int = 100, offset: int = 0) -> tuple[Business, ...]:
        raise NotImplementedError("outside integration fixture scope")

    def store_version(self, version: BusinessVersion) -> None:
        raise NotImplementedError("outside integration fixture scope")

    def versions(self, business_id: UUID) -> tuple[BusinessVersion, ...]:
        raise NotImplementedError("outside integration fixture scope")

    def version(self, business_id: UUID, version_id: UUID) -> BusinessVersion:
        raise NotImplementedError("outside integration fixture scope")

    def reject_proposal(
        self, business_id: UUID, proposal_id: UUID, actor_id: UUID, trace_id: UUID
    ) -> None:
        raise NotImplementedError("outside integration fixture scope")

    def events(self, business_id: UUID) -> tuple[ModelingEvent, ...]:
        raise NotImplementedError("outside integration fixture scope")

    def create(self, blueprint: Blueprint, actor_id: UUID, trace_id: UUID) -> Business:
        now = datetime.now(UTC)
        result = Business(
            id=uuid4(),
            draft_id=uuid4(),
            owner_id=actor_id,
            revision=1,
            blueprint=blueprint,
            created_at=now,
            updated_at=now,
        )
        self.state.data["businesses"][result.id] = result
        self.state.data["revisions"][result.id] = [
            Revision(
                business_id=result.id,
                number=1,
                blueprint=blueprint,
                actor_id=actor_id,
                trace_id=trace_id,
                created_at=now,
            )
        ]
        return result

    def get(self, business_id: UUID) -> Business:
        return self.state.data["businesses"][business_id].model_copy(deep=True)

    def history(self, business_id: UUID) -> tuple[Revision, ...]:
        return tuple(self.state.data["revisions"][business_id])

    def store_proposal(self, proposal: Proposal) -> None:
        assert proposal.id not in self.state.data["proposals"]
        self.state.data["proposals"][proposal.id] = proposal

    def get_proposal(self, business_id: UUID, proposal_id: UUID) -> Proposal:
        result = self.state.data["proposals"][proposal_id]
        assert result.business_id == business_id
        return result.model_copy(deep=True)

    def proposals(self, business_id: UUID) -> tuple[Proposal, ...]:
        return tuple(
            p for p in self.state.data["proposals"].values() if p.business_id == business_id
        )

    def confirm_proposal(self, business_id: UUID, proposal_id: UUID) -> None:
        proposal = self.get_proposal(business_id, proposal_id)
        assert proposal.status == "pending"
        self.state.data["proposals"][proposal_id] = proposal.model_copy(
            update={"status": "confirmed"}
        )

    def save(
        self,
        business_id: UUID,
        expected: int,
        blueprint: Blueprint,
        actor_id: UUID,
        trace_id: UUID,
        operation: str = "draft.saved",
    ) -> Business:
        current = self.get(business_id)
        if current.revision != expected:
            raise RevisionConflict(expected, current.revision)
        now = datetime.now(UTC)
        result = current.model_copy(
            update={"revision": expected + 1, "blueprint": blueprint, "updated_at": now}
        )
        self.state.data["businesses"][business_id] = result
        self.state.data["revisions"][business_id].append(
            Revision(
                business_id=business_id,
                number=result.revision,
                blueprint=blueprint,
                actor_id=actor_id,
                trace_id=trace_id,
                created_at=now,
            )
        )
        return result


class MemoryAnalystRepository:
    def __init__(self, state: MemoryState) -> None:
        self.state = state

    def transaction(self) -> AbstractContextManager[None]:
        return self.state.transaction()

    def archive(self, conversation: AnalystConversation, expected: int) -> None:
        raise NotImplementedError("outside integration fixture scope")

    def archive_record(self, conversation_id: UUID) -> AnalystConversation | None:
        raise NotImplementedError("outside integration fixture scope")

    def pending(
        self, limit: int = 100, after: UUID | None = None
    ) -> tuple[StoredAnalystTurn, ...]:
        raise NotImplementedError("outside integration fixture scope")

    def pending_provider(
        self, identifiers: tuple[UUID, ...], limit: int = 100
    ) -> tuple[StoredAnalystTurn, ...]:
        raise NotImplementedError("outside integration fixture scope")

    def events(self, conversation_id: UUID) -> tuple[AnalystEvent, ...]:
        raise NotImplementedError("outside integration fixture scope")

    def get(self, identifier: UUID) -> AnalystConversation:
        return self.state.data["conversations"][identifier].model_copy(deep=True)

    def for_business(self, business_id: UUID) -> tuple[AnalystConversation, ...]:
        return tuple(
            row.model_copy(deep=True)
            for row in sorted(
                (
                    item
                    for item in self.state.data["conversations"].values()
                    if item.business_id == business_id
                ),
                key=lambda item: (item.created_at, item.id),
                reverse=True,
            )[:50]
        )

    def existing(self, owner_id: UUID, key: str) -> AnalystConversation | None:
        return next(
            (
                c
                for c in self.state.data["conversations"].values()
                if c.owner_id == owner_id and c.request.idempotency_key == key
            ),
            None,
        )

    def create(self, conversation: AnalystConversation) -> None:
        assert conversation.id not in self.state.data["conversations"]
        self.state.data["conversations"][conversation.id] = conversation

    def turn(self, conversation_id: UUID, identifier: UUID) -> StoredAnalystTurn:
        turn = self.state.data["turns"][identifier]
        assert turn.conversation_id == conversation_id
        return turn.model_copy(deep=True)

    def existing_turn(self, conversation_id: UUID, key: str) -> StoredAnalystTurn | None:
        return next(
            (
                t
                for t in self.state.data["turns"].values()
                if t.conversation_id == conversation_id and t.request.idempotency_key == key
            ),
            None,
        )

    def has_open_turn(self, conversation_id: UUID) -> bool:
        return any(
            turn.conversation_id == conversation_id and turn.status in ("accepted", "generating")
            for turn in self.state.data["turns"].values()
        )

    def save_turn(
        self, turn: StoredAnalystTurn, expected: int, message: AnalystMessage | None = None
    ) -> None:
        previous = self.state.data["turns"].get(turn.id)
        assert (previous.revision if previous else 0) == expected
        self.state.data["turns"][turn.id] = turn
        if message is not None:
            assert message.id not in self.state.data["messages"]
            self.state.data["messages"][message.id] = message

    def messages(self, conversation_id: UUID) -> tuple[AnalystMessage, ...]:
        return tuple(
            m for m in self.state.data["messages"].values() if m.conversation_id == conversation_id
        )

    def context_messages(
        self, conversation_id: UUID, through_message_id: UUID, limit: int = 100
    ) -> tuple[AnalystMessage, ...]:
        values = self.messages(conversation_id)
        end = next(i for i, value in enumerate(values) if value.id == through_message_id)
        return values[max(0, end + 1 - limit) : end + 1]

    def confirmation(self, conversation_id: UUID, key: str) -> AnalystConfirmation | None:
        return self.state.data["confirmations"].get((conversation_id, key))

    def confirm(self, confirmation: AnalystConfirmation) -> None:
        key = (confirmation.conversation_id, confirmation.request.idempotency_key)
        assert key not in self.state.data["confirmations"]
        self.state.data["confirmations"][key] = confirmation


class MemoryAccessRepository:
    def __init__(self, state: MemoryState, role: UUID) -> None:
        self.state, self.version = state, 1
        self.audits: list[AuthorizationDecision] = []
        actions = {
            "model_registry": ("read", "update", "test_connection"),
            "model_credential": ("read", "provision", "use", "revoke"),
            "model_policy": ("read",),
            "business_definition": ("create", "read", "propose", "confirm"),
        }
        self.policies = tuple(
            PermissionPolicy(
                uuid4(),
                role,
                PermissionDomain.PLATFORM,
                action,
                kind,
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for kind, operations in actions.items()
            for action in operations
        )

    def transaction(self) -> AbstractContextManager[None]:
        return self.state.transaction()

    def policy_snapshot(self) -> PolicySnapshot:
        return PolicySnapshot(self.version, self.policies, True)

    def policy_state(self) -> tuple[int, bool]:
        return self.version, True

    def trust_configuration(self) -> tuple[str, str | None]:
        return "TEST", ISSUER

    def append_audit(self, decision: AuthorizationDecision) -> None:
        self.audits.append(decision)

    def append_audits(self, decisions: Sequence[AuthorizationDecision]) -> None:
        self.audits.extend(decisions)

    def revoke_all(self) -> None:
        self.policies = ()
        self.version += 1

    def replace_role_policies(
        self,
        domain: PermissionDomain,
        role_id: UUID,
        policies: tuple[PermissionPolicy, ...],
        *,
        expected_version: int,
        actor_id: UUID,
    ) -> PolicySnapshot:
        raise NotImplementedError("outside integration fixture scope")

    def users(self) -> tuple[PlatformUser, ...]:
        raise NotImplementedError("outside integration fixture scope")

    def user(self, user_id: UUID) -> PlatformUser | None:
        raise NotImplementedError("outside integration fixture scope")

    def assignment_belongs(
        self, domain: PermissionDomain, role_id: UUID, assignment_id: UUID
    ) -> bool:
        raise NotImplementedError("outside integration fixture scope")


class MemoryDirectory:
    def __init__(self, state: MemoryState, actor: Subject, role: UUID) -> None:
        self.state, self.actor, self.role = state, actor, role

    def resolve(self, issuer: str, subject: str) -> Subject | None:
        return self.actor if (issuer, subject) == (ISSUER, "fixture-owner") else None

    def agent_tenant(self, agent_id):  # type: ignore[no-untyped-def]
        return None

    def tenant_names(self, ids):  # type: ignore[no-untyped-def]
        return []

    def principal(self, subject: Subject) -> PrincipalFacts:
        return PrincipalFacts(
            subject,
            enabled=subject == self.actor,
            platform_roles=(self.role,) if subject == self.actor else (),
        )

    def resource(
        self,
        resource_type: str,
        resource_id: UUID | None,
        environment: str = "default",
        administrative: bool = False,
    ) -> ResourceFacts:
        business = self.state.data["businesses"].get(resource_id) if resource_id else None
        return ResourceFacts(
            resource_type,
            PermissionDomain.PLATFORM,
            resource_id,
            environment,
            owner=Subject(business.owner_id, SubjectKind.HUMAN) if business else None,
            facts_complete=resource_id is None or business is not None,
        )


class FixtureVerifier:
    def verify(self, token: str) -> AuthenticatedExternalIdentity:
        if token != FIXTURE_TOKEN:
            raise AuthenticationError()
        return AuthenticatedExternalIdentity(ISSUER, "fixture-owner")


class MemoryMetadata(PostgresModelGovernanceRepository):
    def __init__(self, credentials: CredentialRepository, policy: MetadataRecord) -> None:
        self.credentials, self.policy = credentials, policy

    def get(self, kind: Kind, identity: UUID, revision: int | None = None) -> MetadataRecord:
        record = self.credentials.record if kind == "registry" else self.policy
        assert record.id == identity
        assert revision is None or revision == record.selected_revision
        return record


class MemoryEgress(PostgresEgressRepository):
    def __init__(self, destination: UUID) -> None:
        self.destination = destination
        self.rows = [
            EgressPolicy(
                id=uuid4(),
                revision=1,
                scope="platform",
                environment="TEST",
                destinations=(destination,),
                classifications=("Public",),
            )
        ]

    def visible_policies(self) -> tuple[EgressPolicy, ...]:
        return self.policies()

    def policies(self) -> tuple[EgressPolicy, ...]:
        return tuple(self.rows)

    def add_business(self, identity: UUID) -> None:
        self.rows.append(
            EgressPolicy(
                id=uuid4(),
                revision=1,
                scope="business",
                business_id=identity,
                environment="TEST",
                destinations=(self.destination,),
                classifications=("Public",),
            )
        )


class MemoryLedger(ProviderExecutionRepository):
    def __init__(self, state: MemoryState, credentials: CredentialRepository) -> None:
        self.state, self.credentials = state, credentials

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.state.transaction():
            yield

    def admit(self, value: ProviderAdmission) -> None:
        assert value.id not in self.state.data["admissions"]
        self.state.data["admissions"][value.id] = value

    def admission(self, identity: UUID) -> ProviderAdmission | None:
        return self.state.data["admissions"].get(identity)

    def revoked(self, identity: UUID) -> bool:
        return identity in self.state.data["revoked"]

    def reserve(self, claim: ProviderClaim) -> bool:
        if claim.id in self.state.data["claims"]:
            return False
        admission = self.admission(claim.admission_id)
        assert admission is not None
        previous = [c for c in self.state.data["claims"].values() if c.admission_id == admission.id]
        if (
            len(previous) >= admission.attempt_limit
            or sum(c.reserved_minor_units for c in previous) + claim.reserved_minor_units
            > admission.total_minor_units
        ):
            raise ExecutionError("provider_budget_exhausted")
        self.state.data["claims"][claim.id] = claim
        return True

    def claim(self, identity: UUID) -> ProviderClaim | None:
        return self.state.data["claims"].get(identity)

    def complete(self, completion: ProviderCompletion) -> None:
        assert completion.claim_id in self.state.data["claims"]
        previous = self.state.data["completions"].get(completion.claim_id)
        assert previous is None or previous == completion
        self.state.data["completions"][completion.claim_id] = completion

    def completion(self, identity: UUID) -> ProviderCompletion | None:
        return self.state.data["completions"].get(identity)

    def workload_current(self, claim: ProviderClaim, admission: ProviderAdmission) -> bool:
        if claim.source == "connection_test":
            record = self.credentials.test(claim.source_id)
            return (
                record is not None
                and record.provider_admission_id == admission.id
                and record.result.attempt_count == 1
            )
        return any(
            t.job is not None and t.job.id == claim.source_id and t.status == "generating"
            for t in self.state.data["turns"].values()
        )


class CountingTransport:
    """Observe genuine DSH calls; optional post-return revocation is a test race."""

    evidence_kind: Literal["synthetic_transport"] = "synthetic_transport"

    def __init__(
        self, inner: DshOfflineExecutionTransport, after: Callable[[], None] | None = None
    ) -> None:
        self.inner, self.after, self.calls = inner, after, 0
        self.last_error: str | None = None
        self.exception_type: str | None = None
        self.exception_location: str | None = None

    def evidence(self) -> dict[str, JsonValue]:
        observed = self.inner.last_observation
        allowed_states = {
            "not_sent",
            "complete",
            "unknown",
            "rejected",
            "probe_ok",
            "analyst_valid",
            "invalid",
            "not_checked",
            "reported",
            "unavailable",
        }
        allowed_codes = {
            "auth_rejected",
            "timeout",
            "cancelled",
            "state_changed",
            "internal_error",
            "invalid_content",
            "invalid_config",
            "usage_unavailable",
            "usage_invalid",
            "incomplete_response",
            "validator_unavailable",
        }
        safe: dict[str, JsonValue] = {
            "calls": self.calls,
            "sent": self.inner.sent,
            "transport_error": self.last_error,
            "exception_type": self.exception_type,
            "exception_location": self.exception_location,
            "observed": observed is not None,
        }
        if observed is not None:
            for field in ("transport_state", "content_state", "usage_state"):
                value = observed.get(field)
                safe[field] = (
                    value if isinstance(value, str) and value in allowed_states else "unclassified"
                )
            error = observed.get("error")
            code = error.get("code") if isinstance(error, dict) else None
            safe["error_code"] = (
                code
                if isinstance(code, str) and code in allowed_codes or code is None
                else "unclassified"
            )
            cleanup = observed.get("cleanup_status")
            safe["cleanup_status"] = (
                cleanup
                if isinstance(cleanup, str)
                and cleanup in {"natural_exit", "terminated", "signal_denied", "cleanup_unproven"}
                else "unclassified"
            )
        return safe

    def run_claim(
        self,
        claim: ProviderClaim,
        admission: ProviderAdmission,
        context: JsonValue,
        resolve: Callable[[], SecretStr],
        cancelled: Callable[[], bool],
    ) -> ProviderUsageResult:
        self.calls += 1
        try:
            result = self.inner.run_claim(claim, admission, context, resolve, cancelled)
        except Exception as error:
            name = type(error).__name__
            self.exception_type = (
                name
                if name
                in {
                    "TypeError",
                    "NameError",
                    "KeyError",
                    "ValueError",
                    "AttributeError",
                    "AssertionError",
                    "OSError",
                    "BrokenPipeError",
                    "TimeoutError",
                    "ProviderBoundaryError",
                    "PermissionError",
                    "ProcessLookupError",
                }
                else "unclassified"
            )
            trace = error.__traceback__
            while trace is not None and trace.tb_next is not None:
                trace = trace.tb_next
            if trace is not None:
                code_object = trace.tb_frame.f_code
                self.exception_location = (
                    f"{Path(code_object.co_filename).name}:{code_object.co_name}:{trace.tb_lineno}"
                )
            finite = {
                "provider_configuration_invalid",
                "provider_price_unavailable",
                "provider_budget_insufficient",
                "provider_response_unproven",
                "provider_invalid_key",
                "provider_timeout",
                "provider_usage_unproven",
                "provider_cancelled",
                "provider_offline_pin_invalid",
                "provider_offline_credential_rejected",
                "provider_offline_cleanup_unproven",
            }
            code = str(error)
            self.last_error = code if code in finite else "unclassified"
            raise
        if self.after is not None:
            self.after()
        return result


class IntegrationCase:
    def __init__(self) -> None:
        self.actor, role = Subject(uuid4(), SubjectKind.HUMAN), uuid4()
        self.state = MemoryState()
        self.security = MemoryAccessRepository(self.state, role)
        self.access = AccessApplication(
            self.security,
            MemoryDirectory(self.state, self.actor, role),
            FixtureVerifier(),
            AuthorizationService(CasbinAuthorizationEngine()),
            "TEST",
        )
        self.credential_repository = CredentialRepository(self.actor.id)
        self.credential_repository.record = self.credential_repository.record.model_copy(
            update={
                "configuration": ModelConfiguration(
                    name="Synthetic DSH model",
                    provider="DeepSeek",
                    model_id="deepseek-flash",
                    endpoint="https://api.deepseek.com/chat/completions",
                    type="Chat",
                    location="cloud",
                    environment="TEST",
                )
            }
        )
        self.credentials = ModelCredentialService(
            self.credential_repository,
            PlatformCredentialAuthority(self.access),
            MemoryCredentialStore(),
        )
        self.credentials.provision(
            self.registry_id,
            ProvisionCredential(
                expected_revision=1,
                secret=SecretStr(FIXTURE_KEY),
                reason="Synthetic offline integration",
                idempotency_key=uuid4(),
            ),
            self.actor,
            uuid4(),
        )
        binding = self.credential_repository.binding
        assert binding is not None
        now = datetime.now(UTC)
        policy = MetadataRecord(
            id=uuid4(),
            revision=1,
            selected_revision=1,
            configuration=PolicyConfiguration(
                name="Synthetic policy",
                scope="platform",
                pool="platform_ai",
                environment="TEST",
                data_location="cloud",
                cloud_fallback=False,
                bindings={
                    "business_modeling": ResourceReference(
                        resource_id=self.registry_id, version=str(binding.registry_revision)
                    )
                },
            ),
            actor_id=self.actor.id,
            trace_id=uuid4(),
            created_at=now,
            updated_at=now,
            reason="Synthetic fixture",
        )
        self.metadata = MemoryMetadata(self.credential_repository, policy)
        self.destination = uuid4()
        self.egress = MemoryEgress(self.destination)
        self.ledger = MemoryLedger(self.state, self.credential_repository)
        self.modeling = ModelingService(MemoryBusinessRepository(self.state))
        self.analyst = AnalystApplication(
            ModelingApplication(self.access, self.modeling), MemoryAnalystRepository(self.state)
        )

    @property
    def registry_id(self) -> UUID:
        return self.credential_repository.record.id

    def admission(self, context: ProviderAnalystContext | None = None) -> ProviderAdmission:
        binding, identity, now = self.credential_repository.binding, uuid4(), datetime.now(UTC)
        assert binding is not None

        def reference(identity: UUID, version: str = "1") -> dict[str, UUID | str]:
            return {"resource_id": identity, "version": version}

        configuration = ProviderOperatorConfiguration.model_validate(
            {
                "protocol": "deepseek-chat/1",
                "endpoint": "https://api.deepseek.com/chat/completions",
                "budget_reference": reference(uuid4()),
                "currency": "USD",
                "max_cost_minor_units": 10,
                "max_input_bytes": 16384,
                "max_output_bytes": 262144,
                "timeout_seconds": 30,
                "allowed_context": "analyst-context/1",
                "deepseek": {
                    "model": "deepseek-flash",
                    "max_tokens": 1024,
                    "input_minor_units_per_million": 2,
                    "output_minor_units_per_million": 5,
                    "price_reference": reference(uuid4()),
                    "price_valid_until": now + timedelta(hours=1),
                },
                "evidence": {
                    "pool": "platform_ai",
                    "task": "business_modeling",
                    "provider": reference(uuid4()),
                    "model": reference(binding.registry_id, str(binding.registry_revision)),
                    "policy": reference(self.metadata.policy.id),
                    "destination": reference(self.destination),
                    "credential_reference": reference(binding.generation),
                    "approval": reference(identity),
                    "egress_classification": "Public",
                },
            }
        )
        value = ProviderAdmission(
            id=identity,
            owner_id=self.actor.id,
            registry_id=self.registry_id,
            registry_revision=binding.registry_revision,
            credential_generation=binding.generation,
            policy_id=self.metadata.policy.id,
            policy_revision=1,
            provider_name="DeepSeek",
            model_name="deepseek-flash",
            configuration=configuration,
            allowed_addresses=("1.1.1.1",),
            total_minor_units=10,
            attempt_limit=1,
            expires_at=now + timedelta(hours=1),
            created_at=now,
            trace_id=uuid4(),
            business_id=context.business_id if context else None,
            business_revision=context.business_revision if context else None,
            approved_context_hash=snapshot_hash(context.model_dump(mode="json"))
            if context
            else None,
        )
        self.ledger.admit(value)
        return value

    def execution(
        self, admission: ProviderAdmission, transport: CountingTransport
    ) -> ProviderExecutionService:
        return ProviderExecutionService(
            self.ledger,
            self.credentials,
            self.access,
            self.metadata,
            self.egress,
            admitted_ids=frozenset({admission.id}),
            transport=transport,
        )

    def accept_probe(
        self, transport: CountingTransport
    ) -> tuple[ConnectionTest, RequestConnectionTest, ProviderExecutionService]:
        admission = self.admission()
        execution = self.execution(admission, transport)
        self.credentials.configure_provider(execution, {self.registry_id: admission.id})
        binding = self.credential_repository.binding
        assert binding is not None
        command = RequestConnectionTest(
            expected_revision=binding.registry_revision,
            credential_generation=binding.generation,
            idempotency_key=uuid4(),
        )
        accepted = self.credentials.accept_test(self.registry_id, command, self.actor, uuid4())
        return accepted, command, execution

    def start_turn(self) -> tuple[AnalystConversation, StoredAnalystTurn]:
        with self.access.authenticated(FIXTURE_TOKEN):
            conversation = self.analyst.start(
                AnalystStart(
                    name="Fictional filing",
                    goal="Model a fictional process",
                    channel="web",
                    idempotency_key="integration-start",
                )
            )
            turn = self.analyst.send(
                conversation.id,
                AnalystMessageRequest(
                    expected_conversation_revision=1,
                    expected_business_revision=1,
                    idempotency_key="integration-message",
                    text="Clarify the fictional filing goal",
                ),
            )
        self.egress.add_business(conversation.business_id)
        return conversation, turn

    def analyst_worker(
        self,
        conversation: AnalystConversation,
        turn: StoredAnalystTurn,
        transport: CountingTransport,
    ) -> ProviderAnalystWorker:
        service = ProviderAnalystService(self.analyst.service, self.ledger)
        admission = self.admission(service.context(conversation, turn.id))
        execution = self.execution(admission, transport)
        return ProviderAnalystWorker(
            service, self.access, execution, admissions={turn.id: admission.id}
        )
