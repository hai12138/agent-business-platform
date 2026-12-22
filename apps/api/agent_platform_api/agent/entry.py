from collections.abc import Callable
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from agent_platform_api.authorization.domain import PrincipalFacts, Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.version import snapshot_hash
from agent_platform_api.events.context import event_context
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.request_scope import memoized
from agent_platform_api.role.domain import BusinessRole, BusinessRoleAssignment, RoleStatus
from agent_platform_api.role.repository import RoleRepository
from agent_platform_api.runtime.assignment import subject_matches
from agent_platform_api.tenancy_references import Guard
from agent_platform_api.visitor.scope import current_grant

from .authorization import AgentAuthorization
from .domain import AgentRepository, AgentVersion
from .entry_domain import (
    AgentAvailability,
    AgentEntryContext,
    AgentEntryPolicy,
    AgentEntryRepository,
    AgentRuntimeConfiguration,
    HumanEntrySelector,
    SubjectEntrySelector,
)
from .errors import AgentError
from .knowledge import AgentKnowledge


class AgentRuntimeAdministration:
    """A revised TEST entry policy is not runtime deployment or Business authorization."""

    def __init__(
        self,
        repository: AgentEntryRepository,
        agents: AgentRepository,
        authority: AgentAuthorization,
        roles: RoleRepository[BusinessRole, BusinessRoleAssignment],
        references: Guard | None = None,
    ) -> None:
        self.references = references
        self.visitor_policy: Callable[[AgentVersion], str | None] | None = None
        self.repository, self.agents, self.authority, self.roles = (
            repository,
            agents,
            authority,
            roles,
        )

    def configure(
        self,
        agent_id: UUID,
        version_id: UUID,
        expected: int,
        policy: AgentEntryPolicy,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentRuntimeConfiguration:
        with (
            event_context(actor_id=subject.id, actor_kind=subject.kind.value, trace_id=trace_id),
            self.repository.transaction(),
        ):
            self.authority.require_platform(
                subject, "agent_test_runtime", "deploy", version_id, trace_id
            )
            version = self.agents.version(agent_id, version_id)
            previous = self.repository.find(version_id)
            if expected < 0 or expected != (previous.revision if previous else 0):
                raise AgentError("agent_runtime_revision_conflict")
            self.validate_policy(policy, version)
            self._require_tenant(agent_id, policy)
            if policy.public_visitor:
                code = (
                    self.visitor_policy(version)
                    if self.visitor_policy
                    else "agent_public_unavailable"
                )
                if code is not None:
                    raise AgentError(code)
            config = AgentRuntimeConfiguration(
                id=previous.id if previous else uuid4(),
                agent_id=agent_id,
                agent_version_id=version_id,
                agent_hash=version.integrity_hash,
                revision=expected + 1,
                policy=policy,
                digest="0" * 64,
                actor_id=subject.id,
                trace_id=trace_id,
                configured_at=datetime.now(UTC),
            )
            config = config.model_copy(
                update={"digest": snapshot_hash(config.model_dump(mode="json", exclude={"digest"}))}
            )
            self.repository.save(config, expected)
            return config

    def _require_tenant(self, agent_id: UUID, policy: AgentEntryPolicy) -> None:
        """Audience, selector people and departments must be within the agent's tenant."""
        if self.references is None:
            return
        owner = self.references.tenants.tenants_of("agent", (agent_id,)).get(agent_id)
        persons = set(policy.test_audience_user_ids)
        units: set[UUID] = set()
        if isinstance(policy.access, HumanEntrySelector):
            persons.update(policy.access.user_ids)
        elif isinstance(policy.access, SubjectEntrySelector):
            for item in policy.access.subjects:
                if item.kind == "person":
                    persons.update(item.user_ids)
                else:
                    units.update(item.unit_ids)
        self.references.check(owner, "organization_unit", units)
        self.references.persons(owner, persons)

    def validate_policy(self, policy: AgentEntryPolicy, version: AgentVersion) -> None:
        if not set(policy.channels) <= set(version.configuration.channel_intent):
            raise AgentError("agent_channel_not_declared")
        users = set(policy.test_audience_user_ids)
        if isinstance(policy.access, HumanEntrySelector):
            users.update(policy.access.user_ids)
        elif isinstance(policy.access, SubjectEntrySelector):
            for subject in policy.access.subjects:
                if subject.kind == "person":
                    users.update(subject.user_ids)
        else:
            for identifier in policy.access.role_ids:
                role = self.roles.get_role(identifier)
                if role is None or role.status is not RoleStatus.ACTIVE:
                    raise AgentError("agent_entry_selector_unavailable")
        for identifier in users:
            human = self.authority.repository.user(identifier)
            if human is None or human.status is not LifecycleStatus.ENABLED:
                raise AgentError("agent_entry_selector_unavailable")

    def read(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentRuntimeConfiguration:
        with self.repository.transaction():
            config = self.repository.get(identifier)
            self.authority.require_platform(
                subject, "agent_test_runtime", "read", config.agent_version_id, trace_id
            )
            return config

    def read_version(
        self, agent_id: UUID, version_id: UUID, *, subject: Subject, trace_id: UUID
    ) -> AgentRuntimeConfiguration | None:
        with self.repository.transaction():
            self.authority.require_platform(
                subject, "agent_test_runtime", "read", version_id, trace_id
            )
            self.agents.version(agent_id, version_id)
            config = self.repository.find(version_id)
            if config is not None and (config.agent_id, config.agent_version_id) != (
                agent_id,
                version_id,
            ):
                raise AgentError("agent_runtime_source_mismatch")
            return config

    def history(
        self, identifier: UUID, *, subject: Subject, trace_id: UUID
    ) -> tuple[AgentRuntimeConfiguration, ...]:
        with self.repository.transaction():
            self.read(identifier, subject=subject, trace_id=trace_id)
            return self.repository.history(identifier)


class NewEntryAdmission(Protocol):
    def require_new_entry(
        self,
        configuration: AgentRuntimeConfiguration,
        channel_kind: str,
        subject: Subject,
        trace: UUID,
    ) -> None: ...

    def serves(
        self, configuration: AgentRuntimeConfiguration, channel_kind: str, subject: Subject
    ) -> bool: ...


class AgentEntryService:
    """Current Human/selector intersection; an entry is never a Business execution grant."""

    def __init__(
        self,
        administration: AgentRuntimeAdministration,
        availability: AgentAvailability | None = None,
        *,
        knowledge: AgentKnowledge | None = None,
    ) -> None:
        self.administration, self.availability = administration, availability
        self.knowledge = knowledge
        self.new_admission: NewEntryAdmission | None = None
        # version -> stable code when the version may not be opened to visitors.
        self.visitor_policy: Callable[[AgentVersion], str | None] | None = None

    def require_new_admission(
        self, context: AgentEntryContext, subject: Subject, trace: UUID
    ) -> None:
        if self.new_admission is not None:
            self.new_admission.require_new_entry(
                context.configuration, context.channel, subject, trace
            )

    def require_entry(
        self,
        identifier: UUID,
        channel: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentEntryContext:
        with self.administration.repository.transaction():
            config = self.administration.repository.get(identifier)
            if self.availability is None:
                raise AccessDeniedError()
            self.availability.require(config)
            return self._context(config, channel, subject, "runtime", trace_id)

    def require_test_entry(
        self,
        identifier: UUID,
        channel: str,
        *,
        subject: Subject,
        trace_id: UUID,
    ) -> AgentEntryContext:
        """Trusted candidate-test boundary; independently granted TEST, never an end-user bypass."""
        with self.administration.repository.transaction():
            config = self.administration.repository.get(identifier)
            self.administration.authority.require_platform(
                subject, "agent_test_runtime", "test", config.agent_version_id, trace_id
            )
            return self._context(config, channel, subject, "candidate_test", trace_id)

    def _require_tenant(self, config: AgentRuntimeConfiguration, principal: PrincipalFacts) -> None:
        """The conversing person must belong to the agent's tenant (all-tenant admins exempt)."""
        authority = self.administration.authority
        if not authority.authorization.tenants_enforced:
            return
        tenant = authority.directory.agent_tenant(config.agent_id)
        if tenant is None:
            raise AccessDeniedError()
        if tenant in principal.tenant_ids:
            return
        if not authority.authorization.holds_all_tenants(
            principal, authority.repository.policy_snapshot().policies, config.environment
        ):
            raise AccessDeniedError()

    def _visitor_context(
        self,
        config: AgentRuntimeConfiguration,
        version: AgentVersion,
        channel: str,
        subject: Subject,
        mode: Literal["candidate_test", "runtime"],
        tenant: UUID,
    ) -> AgentEntryContext:
        """The dedicated visitor path: no audience, selector or knowledge permission of a person;
        the entry must be public and the frozen version must be eligible right now."""
        principal = self.administration.authority.directory.principal(subject)
        if (
            mode != "runtime"
            or subject.kind is not SubjectKind.HUMAN
            or not principal.enabled
            or not principal.facts_complete
            or version.integrity_hash != config.agent_hash
            or config.environment != "TEST"
            or not config.policy.public_visitor
            or channel not in ("web", "h5")
            or channel not in config.policy.channels
            or channel not in version.configuration.channel_intent
            or self.visitor_policy is None
            or self.administration.authority.directory.agent_tenant(config.agent_id) != tenant
            or self.visitor_policy(version) is not None
        ):
            raise AccessDeniedError()
        kind: Literal["web", "h5", "wechat"] = "web" if channel == "web" else "h5"
        return AgentEntryContext(config, version, subject, kind, "runtime")

    def _context(
        self,
        config: AgentRuntimeConfiguration,
        channel: str,
        subject: Subject,
        mode: Literal["candidate_test", "runtime"],
        trace_id: UUID,
    ) -> AgentEntryContext:
        principal = self.administration.authority.directory.principal(subject)
        version = memoized(
            (
                "agent_version",
                id(self.administration.agents),
                config.agent_id,
                config.agent_version_id,
            ),
            lambda: self.administration.agents.version(config.agent_id, config.agent_version_id),
        )
        grant = current_grant()
        if grant is not None and subject.id == grant.user:
            return self._visitor_context(config, version, channel, subject, mode, grant.tenant)
        if (
            subject.kind is not SubjectKind.HUMAN
            or not principal.enabled
            or not principal.facts_complete
            or version.integrity_hash != config.agent_hash
            or config.environment != "TEST"
            or channel not in ("web", "h5", "wechat")
            or channel not in config.policy.channels
            or channel not in version.configuration.channel_intent
        ):
            raise AccessDeniedError()
        if subject.id not in config.policy.test_audience_user_ids and not (
            mode == "runtime"
            and self.new_admission is not None
            and self.new_admission.serves(config, channel, subject)
        ):
            raise AccessDeniedError()
        self._require_tenant(config, principal)
        selector = config.policy.access
        if isinstance(selector, HumanEntrySelector):
            permitted = subject.id in selector.user_ids
        elif isinstance(selector, SubjectEntrySelector):
            at = datetime.now(UTC)
            permitted = any(
                subject_matches(principal, item, at, None) for item in selector.subjects
            )
        else:
            permitted = bool(set(selector.role_ids).intersection(principal.business_roles))
        if not permitted:
            raise AccessDeniedError()
        if version.configuration.extra_knowledge:
            if self.knowledge is None:
                raise AgentError("agent_knowledge_policy_unresolved")
            self.knowledge.validate(
                version.configuration.extra_knowledge, subject=subject, trace_id=trace_id
            )
        kind: Literal["web", "h5", "wechat"] = (
            "web" if channel == "web" else "wechat" if channel == "wechat" else "h5"
        )
        return AgentEntryContext(config, version, subject, kind, mode)
