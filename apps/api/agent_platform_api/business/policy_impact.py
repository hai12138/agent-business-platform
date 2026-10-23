"""Retained impact fact, neither execution eligibility nor a public impact page."""
from typing import Literal
from uuid import UUID

from .domain import Definition
from .policy_definition import PositiveRevision


class PolicyImpactItem(Definition):
    business_version_id: UUID
    policy_version: PositiveRevision
    release_state: Literal["frozen", "published"]
