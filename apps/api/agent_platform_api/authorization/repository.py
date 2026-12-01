from collections.abc import Callable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Protocol
from uuid import UUID

from agent_platform_api.identity.domain import PlatformUser

from .domain import (
    AuthorizationDecision,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
)


@dataclass(frozen=True, slots=True)
class PolicySnapshot:
    version: int
    policies: tuple[PermissionPolicy, ...]
    initialized: bool


@dataclass(frozen=True, slots=True)
class AccessEvent:
    id: UUID
    event_type: str
    policy_version: int
    actor_id: UUID
    aggregate_id: UUID
    occurred_at: datetime


class PrincipalDirectory(Protocol):
    def resolve(self, issuer: str, subject: str) -> Subject | None: ...
    def principal(self, subject: Subject) -> PrincipalFacts: ...
    def agent_tenant(self, agent_id: UUID) -> UUID | None: ...
    def tenant_names(self, ids: tuple[UUID, ...] | None) -> list[tuple[UUID, str]]: ...
    def resource(
        self,
        resource_type: str,
        resource_id: UUID | None,
        environment: str = "default",
        administrative: bool = False,
    ) -> ResourceFacts: ...


class AccessRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def policy_state(self) -> tuple[int, bool]: ...
    def trust_configuration(self) -> tuple[str, str | None]: ...
    def policy_snapshot(self) -> PolicySnapshot: ...
    def append_audit(self, decision: AuthorizationDecision) -> None: ...
    def append_audits(self, decisions: Sequence[AuthorizationDecision]) -> None: ...
    def replace_subject_policies(
        self,
        business_id: UUID,
        rows: tuple[dict[str, Any], ...],
        *,
        expected_version: int,
        actor_id: UUID,
    ) -> int: ...
    def subject_policies(self, business_id: UUID) -> tuple[dict[str, Any], ...]: ...
    def replace_role_policies(
        self,
        domain: PermissionDomain,
        role_id: UUID,
        policies: tuple[PermissionPolicy, ...],
        *,
        expected_version: int,
        actor_id: UUID,
    ) -> PolicySnapshot: ...
    def users(self) -> tuple[PlatformUser, ...]: ...
    def user(self, user_id: UUID) -> PlatformUser | None: ...
    def assignment_belongs(
        self, domain: PermissionDomain, role_id: UUID, assignment_id: UUID
    ) -> bool: ...


Command = Callable[[], object]
