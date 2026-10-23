"""Trusted storage reads, not management authorization or current Role eligibility."""
from typing import Protocol
from uuid import UUID

from .domain import ResourceReference
from .policy_definition import PolicyHead, PolicyVersion


class PolicyReadUnavailable(RuntimeError):
    """Missing infrastructure or inconsistent retained facts; never usable fallback data."""


class PolicyReadRepository(Protocol):
    def head(self, business_id: UUID, policy_id: UUID) -> PolicyHead | None: ...

    def version(
        self, business_id: UUID, policy_id: UUID, version: int
    ) -> PolicyVersion | None: ...

    def role_dependencies(
        self, business_id: UUID, policy_id: UUID, version: int
    ) -> tuple[ResourceReference, ...] | None: ...
