"""Finite ID classes for the four verified PostgreSQL directory read shapes."""

from dataclasses import dataclass, fields, replace
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DataScope,
    MembershipFacts,
    PermissionDomain,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.service import AuthorizationService
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory

DIRECTORY_EXCEPTION_LIMIT = 10_000
Resource = Literal[
    "identity_provider", "identity_binding", "organization", "organization_unit", "service_identity"
]


def _utcnow() -> datetime:
    return datetime.now(UTC)


@dataclass(frozen=True, slots=True)
class DirectoryTarget:
    resource: Resource
    parent_id: UUID | None = None

    def __post_init__(self) -> None:
        if self.resource not in (
            "identity_provider",
            "service_identity",
            "identity_binding",
            "organization",
            "organization_unit",
        ) or (self.resource in ("identity_binding", "organization_unit")) != (
            isinstance(self.parent_id, UUID)
        ):
            raise ValueError("unsupported directory target")


@dataclass(frozen=True, slots=True)
class IdProjection:
    default_allowed: bool
    exceptions: tuple[UUID, ...]

    def allows(self, identity: UUID) -> bool:
        return self.default_allowed != (identity in self.exceptions)


def _known_fact_shapes() -> bool:
    expected = {
        ResourceFacts: "resource_type domain id environment organization_id unit_id ancestor_ids "
        "organization_enabled owner business_id business_version_id human_task "
        "administrative_lifecycle facts_complete model_advisory participant_ids initiator_allowed",
        PrincipalFacts: "subject enabled platform_roles business_roles memberships facts_complete "
        "leader_of tenant_ids all_tenants",
        MembershipFacts: "organization_id unit_id ancestor_ids enabled active "
        "effective_from effective_to",
        AuthorizationContext: "principal action resource organization_id evaluated_at",
    }
    return all(
        {field.name for field in fields(kind)} == set(names.split())
        for kind, names in expected.items()
    ) and set(DataScope) == {
        DataScope.ALL,
        DataScope.SELF_OWNED,
        DataScope.EXPLICIT_RESOURCES,
        DataScope.ORGANIZATION,
        DataScope.ORGANIZATION_UNIT,
        DataScope.ORGANIZATION_SUBTREE,
    }


class DirectoryProjection:
    """Original decisions only; no policy predicate or cross-request grant cache."""

    def __init__(self, access: AccessApplication, target: DirectoryTarget) -> None:
        self.started = _utcnow()
        if (
            type(access) is not AccessApplication
            or type(access.directory) is not PostgresPrincipalDirectory
            or type(access.authorization) is not AuthorizationService
            or type(access.authorization._engine) is not CasbinAuthorizationEngine
            or not _known_fact_shapes()
        ):
            raise ValueError("directory projection requires its verified facts and engine")
        self.access, self.target = access, target
        self.principal = access.directory.principal(access.current_subject())
        self.snapshot = access.repository.policy_snapshot()
        identities: set[UUID] = set()
        # Safe superset: never filter policies by role/domain/environment/effect.
        for policy in self.snapshot.policies:
            identities.update(policy.resource_ids)
            self._check_budget(identities)
        for membership in self.principal.memberships:
            identities.update((membership.organization_id, membership.unit_id))
            identities.update(membership.ancestor_ids)
            self._check_budget(identities)
        self.exception_ids = tuple(sorted(identities))
        self.timestamps: list[datetime] = []

    @staticmethod
    def _check_budget(identities: set[UUID]) -> None:
        if len(identities) > DIRECTORY_EXCEPTION_LIMIT:
            # Policy/fact complexity only; never a source-row scan/count limit.
            raise ValueError("directory authorization projection is unavailable")

    def require_parent(self, operation: Operation) -> None:
        self.timestamps.append(self.access.require(operation).timestamp)

    def decide(self, identity: UUID) -> bool:
        target, access = self.target, self.access
        facts = access.directory.resource(
            target.resource, identity, access.environment, administrative=True
        )
        expected = ResourceFacts(
            target.resource,
            PermissionDomain.PLATFORM,
            identity,
            access.environment,
            administrative_lifecycle=True,
        )
        if target.resource == "service_identity":
            expected = replace(expected, owner=Subject(identity, SubjectKind.SERVICE))
        elif target.resource == "identity_binding":
            assert target.parent_id is not None
            expected = replace(expected, owner=Subject(target.parent_id, SubjectKind.HUMAN))
        elif target.resource in ("organization", "organization_unit"):
            if type(facts.organization_enabled) is not bool:
                raise ValueError("directory facts are incomplete")
            expected = replace(
                expected,
                organization_id=identity if target.resource == "organization" else target.parent_id,
                organization_enabled=facts.organization_enabled,
                unit_id=identity if target.resource == "organization_unit" else None,
                ancestor_ids=(identity,) if target.resource == "organization_unit" else (),
            )
        if facts != expected:
            raise ValueError("directory facts do not match the verified equivalence class")
        decision = access.decide("read", target.resource, identity)
        self.timestamps.append(decision.timestamp)
        if decision.decision_code == "engine_unavailable":
            raise ValueError("directory decision engine is unavailable")
        return decision.allowed

    def plan(self, actual: tuple[UUID, ...], representative: UUID | None) -> IdProjection:
        if (
            actual != tuple(sorted(set(actual)))
            or not set(actual).issubset(self.exception_ids)
            or representative is not None
            and representative in self.exception_ids
        ):
            raise ValueError("directory candidates do not match their classes")
        default = self.decide(representative) if representative is not None else False
        flips = tuple(identity for identity in actual if self.decide(identity) != default)
        return IdProjection(default, flips)

    def finish(self) -> None:
        ended = _utcnow()
        instants = (self.started, ended, *self.timestamps)
        if any(value.tzinfo is None or value.utcoffset() is None for value in instants):
            raise ValueError("directory authorization time is unavailable")
        if ended < self.started or any(
            not self.started <= value <= ended for value in self.timestamps
        ):
            raise ValueError("directory authorization time changed")
        for membership in self.principal.memberships:
            for boundary in (membership.effective_from, membership.effective_to):
                if boundary is not None and (
                    boundary.tzinfo is None
                    or boundary.utcoffset() is None
                    or self.started < boundary <= ended
                ):
                    # Covers SQL-excluded records when a grant starts during a read.
                    raise ValueError("directory membership time changed during the read")
        if (
            self.access.repository.policy_snapshot() != self.snapshot
            or self.access.directory.principal(self.access.current_subject()) != self.principal
        ):
            raise ValueError("directory current authorization facts changed")
