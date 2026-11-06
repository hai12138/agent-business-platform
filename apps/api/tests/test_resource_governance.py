from types import SimpleNamespace
from typing import Any, cast
from uuid import UUID

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.authorization.http import _route
from agent_platform_api.resource_governance.authority import ResourceAuthority
from agent_platform_api.resource_governance.models import DirectoryQuery, Edge
from agent_platform_api.resource_governance.repository import (
    Projection,
    asset_href,
    asset_key,
    relationships,
)


def row(kind: str, i: int, version: str = "1", **kw: Any) -> dict[str, Any]:
    return dict(
        kind=kind,
        id=UUID(int=i),
        version=version,
        name=f"{kind} {i}",
        state="Published",
        current=True,
        owner_id=UUID(int=1),
        parent_id=None,
        refs={},
        **kw,
    )


class Access:
    environment = "TEST"

    def __init__(self, deny: set[int] | None = None):
        self.deny = deny or set()
        self.calls: list[tuple[str, str, UUID]] = []

    def decide(self, action: str, kind: str, identity: UUID) -> SimpleNamespace:
        self.calls.append((action, kind, identity))
        return SimpleNamespace(allowed=identity.int not in self.deny)


def project(
    rows: list[dict[str, Any]], edges: list[Edge], denied: set[int] | None = None
) -> Projection:
    return Projection(rows, edges, cast(AccessApplication, Access(denied)))


def edge(a: dict[str, Any], b: dict[str, Any]) -> Edge:
    return Edge(
        source=asset_key(a["kind"], a["id"], a["version"]),
        target=asset_key(b["kind"], b["id"], b["version"]),
        relation="binding",
    )


def test_exact_version_incoming_and_cycle_do_not_mix_other_revisions() -> None:
    old, new = row("knowledge", 1), row("knowledge", 1, "2")
    a, b = row("agent", 2), row("agent", 3)
    p = project([old, new, a, b], [edge(a, old), edge(b, new), edge(b, a), edge(a, b)])
    g = p.graph("knowledge", UUID(int=1), "1")
    assert {a.id for a in g.dependents} == {UUID(int=2)}
    assert {a.id for a in g.impacted} == {UUID(int=2), UUID(int=3)}
    assert new["version"] not in [a.version for a in g.dependencies]
    assert g.mutation_authorized is False


def test_hidden_nodes_and_hidden_bridge_do_not_leak_in_edges_counts_or_traversal() -> None:
    a, b, c = row("knowledge", 1), row("agent", 2), row("release", 3)
    p = project([a, b, c], [edge(b, a), edge(c, b)], {2})
    g = p.graph("knowledge", UUID(int=1), None)
    assert not g.edges and not g.impacted
    assert p.page(DirectoryQuery()).total == 2
    with pytest.raises(HTTPException) as error:
        p.graph("agent", UUID(int=2), None)
    assert error.value.status_code == 404
    assert UUID(int=2).hex not in g.model_dump_json()


def test_search_filters_before_pagination_and_treats_wildcards_literally() -> None:
    rows = [row("knowledge", i) for i in range(1, 9)]
    p = project(rows, [], {2, 4})
    q = DirectoryQuery(query="KNOWLEDGE", limit=2, offset=2)
    page = p.page(q)
    assert page.total == 6 and page.next_offset == 4
    assert [a.id.int for a in page.items] == [5, 6]
    assert p.page(DirectoryQuery(query="%' OR 1=1")).total == 0
    assert p.page(DirectoryQuery(query="nomatch")).items == ()


def test_policy_uses_parent_business_authority_and_historical_versions_check_same_owner() -> None:
    r = row("business_policy", 2)
    r["parent_id"] = UUID(int=7)
    access = Access({7})
    assert not Projection([r], [], cast(AccessApplication, access)).assets
    assert access.calls == [("read", "business_policy_management", UUID(int=7))]


def test_real_relationships_use_recorded_versions_and_no_string_matching() -> None:
    k1, k2 = row("knowledge", 1), row("knowledge", 1, "2")
    a = row("agent", 2)
    a["refs"] = {
        "configuration": {"extra_knowledge": [{"resource_id": str(k1["id"]), "version": "1"}]}
    }
    b = row("business", 3, "26")
    b["name"] = str(k2["id"])
    refs = relationships([k1, k2, a, b], [], [], [], [], [])
    assert [(e.source, e.target) for e in refs] == [
        (asset_key("agent", a["id"], "1"), asset_key("knowledge", k1["id"], "1"))
    ]


def test_business_binding_retains_mutable_role_pin_without_fake_historical_role() -> None:
    b, r = row("business", 1, "26"), row("business_role", 2, "current")
    refs = relationships(
        [b, r],
        [
            dict(
                business_id=b["id"],
                revision=26,
                resource_kind="business_role",
                resource_id=r["id"],
                resource_version="2026-01-01T00:00:00Z",
                path="nodes[1].role",
            )
        ],
        [],
        [],
        [],
        [],
    )
    assert len(refs) == 1 and refs[0].target.endswith("/current")
    assert refs[0].path == "nodes[1].role@2026-01-01T00:00:00Z"


def test_authorized_read_routes_never_admit_mutation() -> None:
    for path in ["/v1/resources/catalog", "/v1/resources/graph/knowledge/" + str(UUID(int=1))]:
        assert _route("GET", path, b"").operation is None
        route = _route("POST", path, b"")
        assert route.operation and route.operation.action == "unknown"


@pytest.mark.parametrize(
    "query", [{"limit": 101}, {"offset": -1}, {"query": "x" * 161}, {"kind": "invented"}]
)
def test_invalid_queries(query: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        DirectoryQuery.model_validate(query)


@pytest.mark.parametrize(
    ("resource", "seam", "method"),
    [
        ("agent_definition", "agents", "require_platform"),
        ("data_source", "integration", "require"),
        ("enterprise_capability", "integration", "require"),
        ("data_egress_policy", "integration", "require"),
        ("knowledge_asset", "content", "require"),
        ("file", "content", "require"),
        ("plugin_manifest", "plugins", "get"),
        ("notification_channel", "channels", "get"),
        ("agent_release", "release", "require"),
        ("conversation_channel_binding", "release", "require"),
    ],
)
def test_resource_reads_delegate_to_owning_authority(resource: str, seam: str, method: str) -> None:
    """Owning registries absent from the generic directory still use their real read checks."""
    from unittest.mock import Mock

    access = Mock(environment="TEST")
    authority = ResourceAuthority.__new__(ResourceAuthority)
    authority.access = access
    owning = Mock()
    setattr(authority, seam, owning)
    record = row("agent", 7)
    check = getattr(owning, method)
    assert authority.allowed(resource, record["id"], record)
    check.assert_called_once()
    args = check.call_args.args
    if seam == "release":
        assert args[0].id == record["id"]
        assert args[0].owner_id == record["owner_id"]
        assert args[0].environment == "TEST" and args[0].action == "read"
    else:
        assert record["id"] in args
    access.decide.assert_not_called()
    check.side_effect = AccessDeniedError()
    assert not authority.allowed(resource, record["id"], record)
    check.side_effect = RuntimeError("owning store unavailable")
    with pytest.raises(RuntimeError, match="owning store unavailable"):
        authority.allowed(resource, record["id"], record)


def test_role_links_use_existing_editor_selection() -> None:
    for kind in ("business_role", "platform_role"):
        r = row(kind, 9, "current")
        assert asset_href(r).endswith("?role=" + str(r["id"]))


def test_identical_agent_reference_rows_keep_draft_and_frozen_sources_distinct() -> None:
    frozen, draft, business = row("agent", 1), row("agent", 1, "draft:1"), row("business", 2)
    frozen["refs"] = draft["refs"] = {"configuration": {}}
    business["parent_id"] = UUID(int=22)
    business["current"] = False
    reference = dict(
        agent_id=frozen["id"],
        revision=1,
        business_version_id=business["parent_id"],
        capability_id=UUID(int=3),
        publication_id=UUID(int=4),
    )
    refs = relationships([frozen, draft, business], [], [reference], [reference.copy()], [], [])
    assert {e.source for e in refs} == {
        asset_key("agent", frozen["id"], "1"),
        asset_key("agent", draft["id"], "draft:1"),
    }
