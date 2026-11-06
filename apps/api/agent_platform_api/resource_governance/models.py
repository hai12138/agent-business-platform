from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import Field

from agent_platform_api.business.domain import Definition

Kind = Literal[
    "business",
    "agent",
    "capability",
    "data_source",
    "knowledge",
    "file",
    "model",
    "model_policy",
    "business_policy",
    "egress_policy",
    "business_role",
    "platform_role",
    "plugin",
    "channel",
    "service",
    "release",
    "channel_binding",
    "workflow_deployment",
]
POLICY_KINDS = {
    "model_policy",
    "business_policy",
    "egress_policy",
    "business_role",
    "platform_role",
}


class Asset(Definition):
    key: str
    kind: Kind
    id: UUID
    version: str
    name: str
    state: str
    current: bool
    owner_id: UUID | None = None
    href: str


class Edge(Definition):
    source: str
    target: str
    relation: str
    path: str = ""


class DirectoryQuery(Definition):
    query: str = Field(default="", max_length=160)
    kind: Kind | None = None
    state: str = Field(default="", max_length=80)
    owner_id: UUID | None = None
    history: bool = False
    policies: bool = False
    offset: int = Field(default=0, ge=0, le=10000)
    limit: int = Field(default=25, ge=1, le=100)


class AssetPage(Definition):
    items: tuple[Asset, ...]
    total: int
    next_offset: int | None
    observed_at: datetime
    scope: Literal["authorized_resources"] = "authorized_resources"


class AssetGraph(Definition):
    asset: Asset
    versions: tuple[Asset, ...]
    dependencies: tuple[Asset, ...]
    dependents: tuple[Asset, ...]
    impacted: tuple[Asset, ...]
    edges: tuple[Edge, ...]
    observed_at: datetime
    scope: Literal["authorized_resources"] = "authorized_resources"
    # A graph observation is never deletion, compatibility or execution approval.
    mutation_authorized: Literal[False] = False
