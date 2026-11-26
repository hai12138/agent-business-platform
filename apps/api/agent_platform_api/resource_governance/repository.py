from collections import deque
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlencode
from uuid import UUID

from fastapi import HTTPException
from psycopg.rows import dict_row

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.content_publication_reads import publication_relation

from . import queries
from .authority import ResourceAuthority
from .models import POLICY_KINDS, Asset, AssetGraph, AssetPage, DirectoryQuery, Edge

MAX_ROWS = 10000
AUTHORITY = {
    "business": "business_definition",
    "agent": "agent_definition",
    "capability": "enterprise_capability",
    "data_source": "data_source",
    "knowledge": "knowledge_asset",
    "file": "file",
    "model": "model_registry",
    "model_policy": "model_policy",
    "business_policy": "business_policy_management",
    "egress_policy": "data_egress_policy",
    "business_role": "business_role",
    "platform_role": "platform_role",
    "plugin": "plugin_manifest",
    "channel": "notification_channel",
    "service": "service_identity",
    "release": "agent_release",
    "channel_binding": "conversation_channel_binding",
    "workflow_deployment": "business_definition",
}
REFERENCE_KINDS = {
    "business_role": "business_role",
    "data_source": "data_source",
    "enterprise_capability": "capability",
    "model": "model",
    "service_identity": "service",
    "knowledge_asset": "knowledge",
    "plugin": "plugin",
    "channel": "channel",
    "business_permission_policy": "business_policy",
    "data_egress_policy": "egress_policy",
}


def asset_key(kind: str, identity: object, version: object) -> str:
    return f"{kind}/{identity}/{version}"


def asset_href(row: dict[str, Any]) -> str:
    identity, kind = str(row["id"]), row["kind"]
    paths = {
        "business": "/businesses/" + identity + "/designer",
        "agent": "/agents/" + identity,
        "capability": "/resources/capabilities/" + identity,
        "data_source": "/resources/data-sources?selected=" + identity,
        "knowledge": "/resources/knowledge/" + identity,
        "file": "/resources/knowledge",
        "model": "/settings/models/" + identity,
        "model_policy": ("/agents/" + str(row["parent_id"]) + "/model-policy")
        if row["parent_id"]
        else "/settings/model-policy",
        "business_policy": "/businesses/" + str(row["parent_id"]) + "/designer",
        "egress_policy": "/resources/data-sources",
        "business_role": "/security/business-roles?role=" + identity,
        "platform_role": "/security/platform-roles?role=" + identity,
        "plugin": "/resources/plugins/" + identity,
        "channel": "/releases/channels?view=notifications",
        "service": "/security/service-identities",
        "release": "/releases/versions",
        "channel_binding": "/releases/channels",
        "workflow_deployment": "/testing?business=" + str(row["parent_id"]),
    }
    path = paths[kind]
    if kind in ("business", "agent") and row.get("parent_id") and not row["current"]:
        path += ("&" if "?" in path else "?") + urlencode({"version": str(row["parent_id"])})
    if kind == "capability":
        path += "?" + urlencode({"version": row["version"]})
    return path


class Projection:
    def __init__(
        self,
        rows: list[dict[str, Any]],
        edges: list[Edge],
        access: AccessApplication,
        allowed: Callable[[str, UUID, dict[str, Any]], bool] | None = None,
    ):
        self.observed_at = datetime.now(UTC)
        self.assets: dict[str, Asset] = {}
        decisions: dict[tuple[str, UUID], bool] = {}
        for row in rows:
            kind = row["kind"]
            target = (
                row["parent_id"]
                if kind in ("business_policy", "workflow_deployment")
                else row["id"]
            )
            authority = (AUTHORITY[kind], UUID(str(target)))
            if authority not in decisions:
                decisions[authority] = (
                    allowed(*authority, row)
                    if allowed
                    else access.decide("read", *authority).allowed
                )
            if not decisions[authority]:
                continue
            asset = Asset(
                key=asset_key(kind, row["id"], row["version"]),
                kind=kind,
                id=row["id"],
                version=row["version"],
                name=row["name"] or str(row["id"]),
                state=row["state"],
                current=row["current"],
                owner_id=row["owner_id"],
                href=asset_href(row),
            )
            self.assets[asset.key] = asset
        # Filter BEFORE traversal/counting. No private names, IDs, edges or hidden counts.
        self.edges = tuple(
            sorted(
                {
                    edge.model_dump_json(): edge
                    for edge in edges
                    if edge.source in self.assets and edge.target in self.assets
                }.values(),
                key=lambda e: (e.source, e.target, e.path),
            )
        )

    def page(self, query: DirectoryQuery) -> AssetPage:
        needle = query.query.strip().casefold()
        rows = sorted(
            (
                a
                for a in self.assets.values()
                if (query.history or a.current)
                and (not query.kind or a.kind == query.kind)
                and (not query.state or a.state == query.state)
                and (not query.owner_id or a.owner_id == query.owner_id)
                and (not query.policies or a.kind in POLICY_KINDS)
                and (not needle or needle in f"{a.name} {a.kind} {a.id} {a.version}".casefold())
            ),
            key=lambda a: (a.kind, str(a.id), a.version),
        )
        end = query.offset + query.limit
        return AssetPage(
            items=tuple(rows[query.offset : end]),
            total=len(rows),
            next_offset=end if end < len(rows) else None,
            observed_at=self.observed_at,
        )

    def graph(self, kind: str, identity: UUID, version: str | None) -> AssetGraph:
        versions = tuple(
            sorted(
                (a for a in self.assets.values() if a.kind == kind and a.id == identity),
                key=lambda a: a.version,
            )
        )
        asset = (
            next((a for a in versions if a.version == version), None)
            if version
            else next((a for a in versions if a.current), None)
        )
        if asset is None:
            raise HTTPException(404, "resource_not_visible")
        outgoing = {e.target for e in self.edges if e.source == asset.key}
        incoming = {e.source for e in self.edges if e.target == asset.key}
        reached, pending = {asset.key}, deque([asset.key])
        reverse: dict[str, set[str]] = {}
        for e in self.edges:
            reverse.setdefault(e.target, set()).add(e.source)
        while pending:
            for key in reverse.get(pending.popleft(), ()):
                if key not in reached:
                    reached.add(key)
                    pending.append(key)

        def selected(keys: set[str]) -> tuple[Asset, ...]:
            return tuple(self.assets[key] for key in sorted(keys))

        related = reached | outgoing
        return AssetGraph(
            asset=asset,
            versions=versions,
            dependencies=selected(outgoing),
            dependents=selected(incoming),
            impacted=selected(reached - {asset.key}),
            edges=tuple(e for e in self.edges if e.source in related and e.target in related),
            observed_at=self.observed_at,
        )


def relationships(
    rows: list[dict[str, Any]],
    business: list[dict[str, Any]],
    agent: list[dict[str, Any]],
    drafts: list[dict[str, Any]],
    knowledge: list[dict[str, Any]],
    policies: list[dict[str, Any]],
) -> list[Edge]:
    index = {(r["kind"], str(r["id"]), r["version"]): r for r in rows}
    heads = {(r["kind"], str(r["id"])): r for r in rows if r["current"]}
    frozen = {
        str(r["parent_id"]): r
        for r in rows
        if r["kind"] in ("business", "agent") and not r["current"]
    }
    edges: list[Edge] = []

    def add(
        source: dict[str, Any],
        kind: str,
        identity: object,
        version: object | None,
        relation: str,
        path: str = "",
    ) -> None:
        target = (
            heads.get((kind, str(identity)))
            if version is None
            else index.get((kind, str(identity), str(version)))
        )
        if target is not None:
            edges.append(
                Edge(
                    source=asset_key(source["kind"], source["id"], source["version"]),
                    target=asset_key(kind, target["id"], target["version"]),
                    relation=relation,
                    path=path,
                )
            )

    for row in rows:
        refs = row["refs"]
        if row["kind"] == "capability":
            add(row, "data_source", refs["source_id"], None, "source")
        if row["kind"] == "agent":
            config = refs["configuration"]
            for ref in config.get("extra_knowledge", []):
                add(row, "knowledge", ref["resource_id"], ref["version"], "extra_knowledge")
            chosen = config.get("model")
            ref = config.get("model_policy")
            if chosen:
                add(row, "model", chosen["resource_id"], chosen["version"], "model")
            elif ref:
                add(row, "model_policy", ref["resource_id"], ref["version"], "model_policy")
        if row["kind"] == "model_policy":
            ref = refs.get("parent_policy")
            if ref:
                add(row, "model_policy", ref["resource_id"], ref["version"], "parent_policy")
            for key, ref in (refs.get("bindings") or {}).items():
                add(row, "model", ref["resource_id"], ref["version"], "model_binding", key)
        if row["kind"] == "knowledge":
            for prefix in ("embedding", "reranker"):
                if refs.get(prefix + "_id"):
                    add(row, "model", refs[prefix + "_id"], refs[prefix + "_version"], prefix)
        if row["kind"] in ("release", "workflow_deployment"):
            target = frozen.get(
                str(refs.get("agent_version_id") or refs.get("business_version_id"))
            )
            if target:
                add(row, target["kind"], target["id"], target["version"], "deployment")
        if row["kind"] == "channel_binding" and refs.get("deployment_id"):
            add(row, "release", refs["deployment_id"], None, "routing")
    for edge in business:
        kind = REFERENCE_KINDS.get(edge["resource_kind"])
        if not kind:
            continue  # workflow is a Business-owned definition, not an enterprise asset.
        for version in (str(edge["revision"]), "draft:" + str(edge["revision"])):
            source = index.get(("business", str(edge["business_id"]), version))
            if source:
                current = kind in ("business_role", "service", "data_source", "egress_policy")
                add(
                    source,
                    kind,
                    edge["resource_id"],
                    None if current else edge["resource_version"],
                    "binding",
                    edge["path"] + "@" + edge["resource_version"],
                )
    for edge, prefix in [(e, "") for e in agent] + [(e, "draft:") for e in drafts]:
        version = prefix + str(edge["revision"])
        source = index.get(("agent", str(edge["agent_id"]), version))
        target = frozen.get(str(edge["business_version_id"]))
        if source and target:
            add(
                source,
                "business",
                target["id"],
                target["version"],
                "published_capability",
                str(edge.get("capability_name") or edge["capability_id"])
                + " · "
                + str(edge["publication_id"]),
            )
    for edge in knowledge:
        source = index.get(("knowledge", str(edge["asset_id"]), str(edge["revision"])))
        if source:
            add(source, "file", edge["file_id"], "1", "source_file")
    for edge in policies:
        source = index.get(("business_policy", str(edge["policy_id"]), str(edge["version"])))
        if source:
            add(source, "business_role", edge["role_id"], None, "policy_role", edge["role_version"])
    return edges


class ResourceRepository:
    def __init__(self, dsn: str):
        self.dsn = dsn

    def projection(self, access: AccessApplication) -> Projection:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:

            def read(statement: str, params: dict[str, str] | None = None) -> list[dict[str, Any]]:
                result = connection.execute(
                    "SELECT * FROM (" + statement + ") projection LIMIT 10001", params
                ).fetchall()
                if len(result) > MAX_ROWS:
                    raise HTTPException(503, "resource_projection_capacity_exceeded")
                return result

            publications = publication_relation(connection)
            if publications is None:
                raise HTTPException(503, "knowledge_publication_projection_unavailable")
            rows = read(
                queries.NODES.replace("{publications}", publications),
                {"environment": access.environment},
            )
            edges = relationships(
                rows,
                read(queries.BUSINESS_EDGES),
                read(queries.AGENT_EDGES),
                read(queries.DRAFT_AGENT_EDGES),
                read(queries.KNOWLEDGE_EDGES),
                read(queries.POLICY_EDGES),
            )
            return Projection(rows, edges, access, ResourceAuthority(self.dsn, access).allowed)
