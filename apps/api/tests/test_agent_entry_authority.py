"""Current entry authority through public services and real platform repositories."""

from dataclasses import dataclass
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_agent_assembly_integrity import AssemblyIntegrityScenario
from test_agent_assembly_integrity import assembled_agent as assembled_agent
from test_agent_entry_configuration import entry_database as entry_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_runtime_postgres import runtime_database as runtime_database

from agent_platform_api.agent.entry import AgentEntryService, AgentRuntimeAdministration
from agent_platform_api.agent.entry_domain import (
    AgentEntryContext,
    AgentEntryPolicy,
    AgentRuntimeConfiguration,
    BusinessRoleEntrySelector,
    HumanEntrySelector,
)
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.identity.domain import LifecycleStatus
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.agent_entry_repository import PostgresAgentEntryRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.role_repository import (
    PostgresBusinessRoleRepository,
    PostgresPlatformRoleRepository,
)
from agent_platform_api.role.domain import RoleStatus
from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService


@dataclass(frozen=True)
class EntryAuthorityScenario:
    assembly: AssemblyIntegrityScenario
    administration: AgentRuntimeAdministration
    entry: AgentEntryService
    identities: IdentityService
    business_roles: BusinessRoleService
    platform_roles: PlatformRoleService
    manager_id: UUID

    def configure(self, policy: AgentEntryPolicy) -> AgentRuntimeConfiguration:
        return self.administration.configure(
            self.assembly.draft.id,
            self.assembly.frozen.id,
            0,
            policy,
            subject=self.assembly.source.subject,
            trace_id=uuid4(),
        )


@pytest.fixture
def entry_authority(
    entry_database: str, assembled_agent: AssemblyIntegrityScenario
) -> EntryAuthorityScenario:
    source = assembled_agent.source
    platform_roles = PlatformRoleService(PostgresPlatformRoleRepository(entry_database))
    manager = platform_roles.create_role(code="entry-manager", name="Explicit TEST entry manager")
    for subject in (source.subject, source.other):
        platform_roles.assign_user(manager.id, subject.id)
    access = source.access
    access.replace_role_policies(
        PermissionDomain.PLATFORM,
        manager.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                manager.id,
                PermissionDomain.PLATFORM,
                action,
                "agent_test_runtime",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("read", "test", "deploy", "disable")
        ),
        expected_version=access.policy_snapshot().version,
        actor_id=source.subject.id,
    )
    administration = AgentRuntimeAdministration(
        PostgresAgentEntryRepository(entry_database),
        assembled_agent.service.repository,
        assembled_agent.service.authority,
        PostgresBusinessRoleRepository(entry_database),
    )
    return EntryAuthorityScenario(
        assembled_agent,
        administration,
        AgentEntryService(administration),
        IdentityService(PostgresIdentityRepository(entry_database)),
        BusinessRoleService(PostgresBusinessRoleRepository(entry_database)),
        platform_roles,
        manager.id,
    )


integration = pytest.mark.skipif(DSN is None, reason="isolated DB required")


@pytest.mark.integration
@integration
@pytest.mark.parametrize("revocation", ["assignment", "role"])
def test_business_role_entry_rechecks_current_assignment_and_role_lifecycle(
    entry_authority: EntryAuthorityScenario, revocation: str
) -> None:
    scenario = entry_authority
    subject = scenario.assembly.source.other
    role = scenario.business_roles.create_role(code="entry-audience", name="Entry audience only")
    assignment = scenario.business_roles.assign_user(role.id, subject.id)
    configured = scenario.configure(
        AgentEntryPolicy(
            access=BusinessRoleEntrySelector(role_ids=(role.id,)),
            test_audience_user_ids=(subject.id,),
            channels=("web",),
        )
    )
    admitted = scenario.entry.require_test_entry(
        configured.id, "web", subject=subject, trace_id=uuid4()
    )
    assert admitted.subject == subject and admitted.mode == "candidate_test"
    if revocation == "assignment":
        scenario.business_roles.revoke_assignment(role.id, assignment.id)
    else:
        scenario.business_roles.set_role_status(role.id, RoleStatus.DISABLED)
    with pytest.raises(AccessDeniedError):
        scenario.entry.require_test_entry(configured.id, "web", subject=subject, trace_id=uuid4())
    assert scenario.administration.repository.get(configured.id) == configured
    assert scenario.administration.repository.history(configured.id) == (configured,)
    assert (
        scenario.administration.agents.version(configured.agent_id, configured.agent_version_id)
        == scenario.assembly.frozen
    )


@pytest.mark.integration
@integration
@pytest.mark.parametrize("selector", ["platform_role", "missing_role", "disabled_role"])
def test_runtime_configuration_requires_current_business_role_not_platform_role(
    entry_authority: EntryAuthorityScenario, selector: str
) -> None:
    scenario = entry_authority
    identifier = scenario.manager_id if selector == "platform_role" else uuid4()
    if selector == "disabled_role":
        role = scenario.business_roles.create_role(code="inactive-entry", name="Inactive entry")
        scenario.business_roles.set_role_status(role.id, RoleStatus.DISABLED)
        identifier = role.id
    with pytest.raises(AgentError, match="agent_entry_selector_unavailable"):
        scenario.configure(
            AgentEntryPolicy(
                access=BusinessRoleEntrySelector(role_ids=(identifier,)),
                test_audience_user_ids=(scenario.assembly.source.other.id,),
                channels=("web",),
            )
        )
    assert scenario.administration.repository.find(scenario.assembly.frozen.id) is None


@pytest.mark.integration
@integration
@pytest.mark.parametrize("excluded", ["selector", "audience", "h5", "unknown_channel"])
def test_independent_test_authority_does_not_bypass_selector_audience_or_channel(
    entry_authority: EntryAuthorityScenario, excluded: str
) -> None:
    scenario = entry_authority
    owner, other = scenario.assembly.source.subject, scenario.assembly.source.other
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(
                user_ids=(owner.id,) if excluded == "selector" else (other.id,)
            ),
            test_audience_user_ids=(owner.id,) if excluded == "audience" else (other.id,),
            channels=("web",),
        )
    )
    # An independent granted TEST action is insufficient by itself.
    assert scenario.administration.authority.require_platform(
        other, "agent_test_runtime", "test", configured.agent_version_id, uuid4()
    ).allowed
    channel = "h5" if excluded == "h5" else "mobile" if excluded == "unknown_channel" else "web"
    with pytest.raises(AccessDeniedError):
        scenario.entry.require_test_entry(configured.id, channel, subject=other, trace_id=uuid4())


@pytest.mark.integration
@integration
def test_disabled_human_and_service_cannot_reuse_human_entry(
    entry_authority: EntryAuthorityScenario,
) -> None:
    scenario = entry_authority
    subject = scenario.assembly.source.other
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(subject.id,)),
            test_audience_user_ids=(subject.id,),
            channels=("web",),
        )
    )
    assert (
        scenario.entry.require_test_entry(
            configured.id, "web", subject=subject, trace_id=uuid4()
        ).subject
        == subject
    )
    service = scenario.identities.create_service_identity(name="Non-human entry fixture")
    for nonhuman in (
        Subject(service.id, SubjectKind.SERVICE),
        Subject(subject.id, SubjectKind.SERVICE),
    ):
        with pytest.raises(AccessDeniedError):
            scenario.entry.require_test_entry(
                configured.id, "web", subject=nonhuman, trace_id=uuid4()
            )
    scenario.identities.set_platform_user_status(subject.id, LifecycleStatus.DISABLED)
    with pytest.raises(AccessDeniedError):
        scenario.entry.require_test_entry(configured.id, "web", subject=subject, trace_id=uuid4())
    assert scenario.administration.repository.get(configured.id) == configured


@pytest.mark.integration
@integration
def test_revoking_test_action_denies_new_tests_while_independent_read_remains(
    entry_authority: EntryAuthorityScenario,
) -> None:
    scenario = entry_authority
    source = scenario.assembly.source
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(source.other.id,)),
            test_audience_user_ids=(source.other.id,),
            channels=("web",),
        )
    )
    assert (
        scenario.entry.require_test_entry(
            configured.id, "web", subject=source.other, trace_id=uuid4()
        ).mode
        == "candidate_test"
    )
    source.access.replace_role_policies(
        PermissionDomain.PLATFORM,
        scenario.manager_id,
        tuple(
            PermissionPolicy(
                uuid4(),
                scenario.manager_id,
                PermissionDomain.PLATFORM,
                action,
                "agent_test_runtime",
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action in ("read", "deploy", "disable")
        ),
        expected_version=source.access.policy_snapshot().version,
        actor_id=source.subject.id,
    )
    assert (
        scenario.administration.read(configured.id, subject=source.other, trace_id=uuid4())
        == configured
    )
    with pytest.raises(AccessDeniedError):
        scenario.entry.require_test_entry(
            configured.id, "web", subject=source.other, trace_id=uuid4()
        )


@pytest.mark.integration
@integration
def test_entry_configuration_and_admission_never_install_business_permission(
    entry_authority: EntryAuthorityScenario,
) -> None:
    scenario = entry_authority
    source, other = scenario.assembly.source, scenario.assembly.source.other
    role = scenario.business_roles.create_role(code="entry-only", name="Entry without execution")
    scenario.business_roles.assign_user(role.id, other.id)
    policies = source.access.policy_snapshot()
    assignments = scenario.business_roles.list_user_assignments(other.id)
    configured = scenario.configure(
        AgentEntryPolicy(
            access=BusinessRoleEntrySelector(role_ids=(role.id,)),
            test_audience_user_ids=(other.id,),
            channels=("web",),
        )
    )
    assert (
        scenario.entry.require_test_entry(
            configured.id, "web", subject=other, trace_id=uuid4()
        ).subject
        == other
    )
    assert source.access.policy_snapshot() == policies
    assert scenario.business_roles.list_user_assignments(other.id) == assignments
    with pytest.raises(AccessDeniedError):
        source.services.testing.authorization.require(
            other,
            source.candidate.declaration,
            ResourceFacts(
                "business_capability",
                PermissionDomain.BUSINESS,
                source.candidate.declaration.id,
                environment="TEST",
                business_id=source.version.business_id,
                business_version_id=source.version.id,
            ),
            uuid4(),
        )


@pytest.mark.parametrize(
    "invalid",
    [
        "empty_users",
        "empty_roles",
        "empty_audience",
        "empty_channels",
        "duplicate_users",
        "duplicate_roles",
        "duplicate_audience",
        "duplicate_channels",
        "mixed_selector",
        "platform_roles",
        "unknown_selector_field",
        "actor_id",
        "enabled",
        "passed",
        "permission",
    ],
)
def test_entry_policy_is_closed_and_rejects_empty_or_duplicate_selectors(invalid: str) -> None:
    identifier = str(uuid4())
    payload: dict[str, object] = {
        "access": {"kind": "users", "user_ids": [identifier]},
        "test_audience_user_ids": [identifier],
        "channels": ["web"],
    }
    if invalid in ("empty_users", "duplicate_users"):
        payload["access"] = {
            "kind": "users",
            "user_ids": [] if invalid == "empty_users" else [identifier, identifier],
        }
    elif invalid in ("empty_roles", "duplicate_roles"):
        payload["access"] = {
            "kind": "business_roles",
            "role_ids": [] if invalid == "empty_roles" else [identifier, identifier],
        }
    elif invalid in ("empty_audience", "duplicate_audience"):
        payload["test_audience_user_ids"] = (
            [] if invalid == "empty_audience" else [identifier, identifier]
        )
    elif invalid in ("empty_channels", "duplicate_channels"):
        payload["channels"] = [] if invalid == "empty_channels" else ["web", "web"]
    elif invalid == "mixed_selector":
        payload["access"] = {"kind": "users", "user_ids": [identifier], "role_ids": [identifier]}
    elif invalid == "platform_roles":
        payload["access"] = {"kind": "platform_roles", "role_ids": [identifier]}
    elif invalid == "unknown_selector_field":
        payload["access"] = {"kind": "users", "user_ids": [identifier], "allow_all": True}
    else:
        payload[invalid] = True
    with pytest.raises(ValidationError):
        AgentEntryPolicy.model_validate(payload)


class _Admission:
    def __init__(self, serves: bool) -> None:
        self.answer = serves
        self.asked: list[tuple[UUID, str, UUID]] = []

    def serves(
        self, configuration: AgentRuntimeConfiguration, channel_kind: str, subject: Subject
    ) -> bool:
        self.asked.append((configuration.id, channel_kind, subject.id))
        return self.answer

    def require_new_entry(
        self,
        configuration: AgentRuntimeConfiguration,
        channel_kind: str,
        subject: Subject,
        trace: UUID,
    ) -> None:
        return None


@pytest.mark.integration
@integration
def test_a_live_release_binding_lets_the_access_selector_decide_not_the_test_audience(
    entry_authority: EntryAuthorityScenario,
) -> None:
    """CR-RELEASED-ACCESS-20261222: after publication the test audience stops limiting use."""
    scenario = entry_authority
    owner, other = scenario.assembly.source.subject, scenario.assembly.source.other
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id, other.id)),
            test_audience_user_ids=(owner.id,),
            channels=("web",),
        )
    )
    entry = scenario.entry

    def runtime(subject: Subject) -> AgentEntryContext:
        return entry._context(configured, "web", subject, "runtime", uuid4())

    # a) nothing serves it: the test audience still decides (unchanged)
    with pytest.raises(AccessDeniedError):
        runtime(other)
    # b) a live binding serves exactly this configuration
    entry.new_admission = serving = _Admission(True)
    assert runtime(other).mode == "runtime"
    assert serving.asked == [(configured.id, "web", other.id)]
    # the cheap path first: a member of the test audience never asks the release
    serving.asked.clear()
    assert runtime(owner).mode == "runtime"
    assert serving.asked == []
    # not serving (older revision, disabled channel, narrower channel audience ...): denied
    entry.new_admission = _Admission(False)
    with pytest.raises(AccessDeniedError):
        runtime(other)
    # candidate_test mode never consults the release
    entry.new_admission = serving = _Admission(True)
    with pytest.raises(AccessDeniedError):
        entry._context(configured, "web", other, "candidate_test", uuid4())
    assert serving.asked == []


@pytest.mark.integration
@integration
def test_a_serving_binding_does_not_bypass_the_access_selector(
    entry_authority: EntryAuthorityScenario,
) -> None:
    scenario = entry_authority
    owner, other = scenario.assembly.source.subject, scenario.assembly.source.other
    configured = scenario.configure(
        AgentEntryPolicy(
            access=HumanEntrySelector(user_ids=(owner.id,)),
            test_audience_user_ids=(owner.id,),
            channels=("web",),
        )
    )
    scenario.entry.new_admission = _Admission(True)
    with pytest.raises(AccessDeniedError):
        scenario.entry._context(configured, "web", other, "runtime", uuid4())
