from __future__ import annotations

from types import SimpleNamespace
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException

from agent_platform_api import tenancy_api
from agent_platform_api.tenancy_api import MAX_IDS, ownership

MANAGES_TENANCY = True
T1, T2 = uuid4(), uuid4()


class Access:
    def __init__(self, readable: set[UUID]) -> None:
        self.readable = readable
        self.directory = SimpleNamespace(tenant_names=lambda _ids: [(T1, "一组"), (T2, "二组")])

    def decide(self, _action: str, _type: str, identity: UUID) -> SimpleNamespace:
        return SimpleNamespace(allowed=identity in self.readable)


class References:
    def __init__(self, owners: dict[UUID, UUID | None]) -> None:
        self.owners = owners

    def tenants_of(self, _kind: str, ids: list[UUID]) -> dict[UUID, UUID | None]:
        return {i: self.owners[i] for i in ids if i in self.owners}


def call(access: Access, references: References, kind: str, ids: list[UUID]):  # type: ignore[no-untyped-def]
    request = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(reference_tenants=references))
    )
    return ownership(request, access, kind, ",".join(map(str, ids)))  # type: ignore[arg-type]


def test_cross_tenant_ids_are_omitted_for_ordinary_users_and_included_for_admins() -> None:
    mine, theirs, ghost = uuid4(), uuid4(), uuid4()
    refs = References({mine: T1, theirs: T2})
    ordinary = call(Access({mine}), refs, "business", [mine, theirs, ghost])
    assert [(i.id, i.tenant_id, i.tenant_name) for i in ordinary.items] == [(mine, T1, "一组")]
    admin = call(Access({mine, theirs}), refs, "business", [mine, theirs, ghost])
    assert {(i.id, i.tenant_name) for i in admin.items} == {(mine, "一组"), (theirs, "二组")}


def test_platform_scope_egress_has_no_tenant(monkeypatch: pytest.MonkeyPatch) -> None:
    shared, scoped = uuid4(), uuid4()
    monkeypatch.setattr(
        tenancy_api.ManagementAuthorization,
        "decision",
        lambda _self, _action, _type, _id: SimpleNamespace(allowed=True),
    )
    response = call(
        Access(set()),
        References({shared: None, scoped: T2}),
        "data_egress_policy",
        [shared, scoped],
    )
    by_id = {i.id: i for i in response.items}
    assert by_id[shared].tenant_id is None and by_id[shared].tenant_name is None
    assert by_id[scoped].tenant_name == "二组"


def test_capability_ownership_uses_the_catalog_id_and_latest_version(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    capability = uuid4()
    seen: list[UUID] = []
    monkeypatch.setattr(
        tenancy_api.ManagementAuthorization,
        "decision",
        lambda _self, _action, _type, identity: (
            seen.append(identity),
            SimpleNamespace(allowed=True),
        )[1],
    )
    registry = SimpleNamespace(
        versions=lambda _id: (SimpleNamespace(version=1), SimpleNamespace(version=3))
    )
    request = SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                reference_tenants=References({capability: T1}), capability_registry=registry
            )
        )
    )
    response = ownership(request, Access(set()), "enterprise_capability", str(capability))  # type: ignore[arg-type]
    assert (
        [i.id for i in response.items] == [capability] and len(seen) == 1 and seen[0] != capability
    )


def test_ids_are_validated() -> None:
    refs = References({})
    with pytest.raises(HTTPException):
        call(Access(set()), refs, "business", [])
    with pytest.raises(HTTPException):
        call(Access(set()), refs, "business", [uuid4() for _ in range(MAX_IDS + 1)])
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(reference_tenants=refs)))
    with pytest.raises(HTTPException):
        ownership(request, Access(set()), "business", "not-a-uuid")  # type: ignore[arg-type]
