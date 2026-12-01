from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from uuid import UUID


class SubjectKind(StrEnum):
    HUMAN = "human"
    SERVICE = "service"


class PermissionDomain(StrEnum):
    PLATFORM = "platform"
    BUSINESS = "business"


class DecisionEffect(StrEnum):
    ALLOW = "allow"
    DENY = "deny"


class DataScope(StrEnum):
    ALL = "all"
    ORGANIZATION = "organization"
    ORGANIZATION_UNIT = "organization_unit"
    ORGANIZATION_SUBTREE = "organization_subtree"
    SELF_OWNED = "self_owned"
    EXPLICIT_RESOURCES = "explicit_resources"


class TaskActorRelation(StrEnum):
    ASSIGNEE = "assignee"
    CANDIDATE_ROLE = "candidate_role"
    OWNER = "owner"
    CANDIDATE_USER = "candidate_user"
    PARTICIPANT = "participant"
    DELEGATE = "delegate"
    APPLICANT = "applicant"


@dataclass(frozen=True, slots=True)
class Subject:
    id: UUID
    kind: SubjectKind


@dataclass(frozen=True, slots=True)
class MembershipFacts:
    organization_id: UUID
    unit_id: UUID
    ancestor_ids: tuple[UUID, ...]
    enabled: bool = True
    active: bool = True
    effective_from: datetime | None = None
    effective_to: datetime | None = None


@dataclass(frozen=True, slots=True)
class PrincipalFacts:
    """Resolved current facts, not external claims or a client-provided role list.

    Role IDs include only active roles with current non-revoked assignments. Membership
    enabled means the Organization, Unit and every ancestor are currently enabled.
    """

    subject: Subject
    enabled: bool
    platform_roles: tuple[UUID, ...] = ()
    business_roles: tuple[UUID, ...] = ()
    memberships: tuple[MembershipFacts, ...] = ()
    facts_complete: bool = True
    leader_of: tuple[UUID, ...] = ()
    tenant_ids: tuple[UUID, ...] = field(default=(), kw_only=True)
    all_tenants: bool = field(default=False, kw_only=True)


@dataclass(frozen=True, slots=True)
class HumanTaskFacts:
    """Authoritative permission constraints only; no workflow state machine."""

    allowed_relations: tuple[TaskActorRelation, ...]
    assignee: Subject | None = None
    candidate_role_ids: tuple[UUID, ...] = ()
    applicant: Subject | None = None
    forbid_self_approval: bool | None = None
    facts_complete: bool = True
    candidate_user_ids: tuple[UUID, ...] = ()
    participant_ids: tuple[UUID, ...] = ()
    delegate: Subject | None = None


@dataclass(frozen=True, slots=True)
class ModelAdvisoryFacts:
    """Current registry/child facts for action-aware UI decisions, never caller claims."""

    registry_disabled: bool
    credential_exists: bool | None = None
    credential_owner: Subject | None = None


@dataclass(frozen=True, slots=True)
class ResourceFacts:
    resource_type: str
    domain: PermissionDomain
    id: UUID | None = None
    environment: str = "default"
    organization_id: UUID | None = None
    unit_id: UUID | None = None
    ancestor_ids: tuple[UUID, ...] = ()
    organization_enabled: bool | None = None
    owner: Subject | None = None
    business_id: UUID | None = None
    business_version_id: UUID | None = None
    human_task: HumanTaskFacts | None = None
    administrative_lifecycle: bool = False
    facts_complete: bool = True
    model_advisory: ModelAdvisoryFacts | None = None
    participant_ids: tuple[UUID, ...] = field(default=(), kw_only=True)
    initiator_allowed: bool | None = field(default=None, kw_only=True)


@dataclass(frozen=True, slots=True)
class AuthorizationContext:
    principal: PrincipalFacts
    action: str
    resource: ResourceFacts
    organization_id: UUID | None = None
    evaluated_at: datetime | None = None


@dataclass(frozen=True, slots=True)
class PermissionPolicy:
    id: UUID
    role_id: UUID
    domain: PermissionDomain
    action: str
    resource_type: str
    effect: DecisionEffect
    scope: DataScope = DataScope.ALL
    environment: str = "default"
    resource_ids: tuple[UUID, ...] = ()
    business_id: UUID | None = None
    business_version_id: UUID | None = None
    enabled: bool = True
    subject: str | None = field(default=None, kw_only=True)
    field_scope: str | None = field(default=None, kw_only=True)
    participant_only: bool = field(default=False, kw_only=True)


@dataclass(frozen=True, slots=True)
class EngineVerdict:
    decision: DecisionEffect
    decision_code: str


@dataclass(frozen=True, slots=True)
class AuthorizationDecision:
    subject_id: UUID
    subject_type: SubjectKind
    action: str
    resource_type: str
    resource_id: UUID | None
    decision: DecisionEffect
    decision_code: str
    reason: str
    policy_version: int
    trace_id: str
    timestamp: datetime

    @property
    def allowed(self) -> bool:
        return self.decision is DecisionEffect.ALLOW
