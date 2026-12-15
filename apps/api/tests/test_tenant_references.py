from __future__ import annotations

from collections.abc import Collection
from uuid import UUID, uuid4

import pytest

from agent_platform_api.authorization.errors import (
    CrossTenantReferenceError,
    TenantSelectionRequiredError,
)
from agent_platform_api.authorization.tenancy import TenantView, creation_tenant, tenant_view
from agent_platform_api.tenancy_references import Guard, require_same_tenant

MANAGES_TENANCY = True
T1, T2 = uuid4(), uuid4()


def test_creation_tenant_branches() -> None:
    with pytest.raises(TenantSelectionRequiredError):
        creation_tenant()
    assert creation_tenant(T2) == T2
    with tenant_view(TenantView(frozenset({T1, T2}), T2)):
        assert creation_tenant() == T2
        assert creation_tenant(T1) == T1
    with tenant_view(TenantView(frozenset({T1}), None)):
        assert creation_tenant() == T1
    with tenant_view(TenantView(frozenset({T1, T2}), None)):
        with pytest.raises(TenantSelectionRequiredError):
            creation_tenant()
    with tenant_view(TenantView(None, None, T1)):
        assert creation_tenant() == T1
    with tenant_view(TenantView(None, None, None)):
        with pytest.raises(TenantSelectionRequiredError):
            creation_tenant()
    with tenant_view(TenantView(frozenset(), None)):
        with pytest.raises(TenantSelectionRequiredError):
            creation_tenant()


class Fake:
    def __init__(
        self,
        owners: dict[UUID, UUID | None],
        people: dict[UUID, tuple[UUID, ...]],
        admins: Collection[UUID] = (),
    ) -> None:
        self.owners, self.people, self.admins = owners, people, set(admins)

    def tenants_of(self, kind: str, ids: Collection[UUID]) -> dict[UUID, UUID | None]:
        return {i: self.owners[i] for i in ids if i in self.owners}

    def person_tenants(self, user_id: UUID) -> tuple[UUID, ...]:
        return self.people.get(user_id, ())

    def holds_all_tenants(self, user_id: UUID) -> bool:
        return user_id in self.admins


def test_guard_allows_same_tenant_shared_and_missing_rows() -> None:
    mine, shared, other, ghost = uuid4(), uuid4(), uuid4(), uuid4()
    guard = Guard(Fake({mine: T1, shared: None, other: T2}, {}))
    guard.check(T1, "data_source", {mine, shared, ghost})
    guard.check(None, "data_source", {other})
    with pytest.raises(CrossTenantReferenceError):
        guard.check(T1, "data_source", {mine, other})
    with pytest.raises(CrossTenantReferenceError):
        require_same_tenant(T1, {other: T2})


def test_guard_requires_persons_with_membership_in_the_tenant() -> None:
    member, outsider, loner = uuid4(), uuid4(), uuid4()
    guard = Guard(Fake({}, {member: (T1, T2), outsider: (T2,)}))
    guard.persons(T1, {member})
    for person in (outsider, loner):
        with pytest.raises(CrossTenantReferenceError):
            guard.persons(T1, {person})


def test_blueprint_references_find_tenant_owned_ids_and_subjects() -> None:
    from agent_platform_api.business.domain import Blueprint, Metadata
    from agent_platform_api.business.tenant_references import blueprint_references

    found, units, persons = blueprint_references(
        Blueprint(metadata=Metadata(name="A business", purpose="Tenant references"))
    )
    assert all(not ids for ids in found.values()) and not units and not persons


def _blueprint_data() -> tuple[dict[str, object], dict[str, UUID]]:
    ids = {
        name: uuid4()
        for name in (
            "source",
            "capability",
            "service",
            "asset",
            "plugin",
            "channel",
            "egress",
            "field_source",
            "field_egress",
            "cfg_plugin",
            "calendar",
            "notify",
            "rt_manifest",
            "rt_service",
            "rt_calendar",
            "rt_channel",
            "node_cap",
            "node_service",
            "unit",
            "person",
        )
    }
    kinds = {
        "source": "data_source",
        "capability": "enterprise_capability",
        "service": "service_identity",
        "asset": "knowledge_asset",
        "plugin": "plugin",
        "channel": "channel",
        "egress": "data_egress_policy",
    }
    requirements = [
        {"id": str(uuid4()), "kind": kind, "name": name} for name, kind in kinds.items()
    ]
    bindings = [
        {
            "requirement_id": req["id"],
            "reference": {"resource_id": str(ids[req["name"]]), "version": "1"},
        }
        for req in requirements
    ]
    ref = lambda name: {"resource_id": str(ids[name]), "version": "1"}  # noqa: E731
    data: dict[str, object] = {
        "requirements": requirements,
        "bindings": bindings,
        "fields": [
            {"source": {"source": ref("field_source")}, "egress_policy": ref("field_egress")}
        ],
        "configuration": {
            "plugins": [{"plugin": ref("cfg_plugin")}],
            "sla": [{"calendar": ref("calendar")}],
            "notifications": [{"channel": ref("notify")}],
        },
        "plugin_runtime": {
            "bindings": [
                {
                    "manifest": ref("rt_manifest"),
                    "service_identity": ref("rt_service"),
                    "calendar": ref("rt_calendar"),
                    "channel": ref("rt_channel"),
                }
            ]
        },
        "runtime_definition": {
            "human_tasks": [
                {
                    "scope": {
                        "subjects": [
                            {"kind": "org_unit", "unit_ids": [str(ids["unit"])]},
                            {"kind": "person", "user_ids": [str(ids["person"])]},
                        ]
                    }
                }
            ],
            "capability_nodes": [
                {
                    "capability": {"capability_id": str(ids["node_cap"]), "version": 1},
                    "service_identity_id": str(ids["node_service"]),
                }
            ],
        },
        "capabilities": [],
    }
    return data, ids


def test_blueprint_extractor_and_guard_cover_every_reference_branch() -> None:
    from types import SimpleNamespace

    from agent_platform_api.business.tenant_references import blueprint_references, check_blueprint

    data, ids = _blueprint_data()
    blueprint = SimpleNamespace(model_dump=lambda mode=None: data)
    found, units, persons = blueprint_references(blueprint)  # type: ignore[arg-type]
    assert found["data_source"] == {ids["source"], ids["field_source"]}
    assert found["enterprise_capability"] == {ids["capability"], ids["node_cap"]}
    assert found["service_identity"] == {ids["service"], ids["rt_service"], ids["node_service"]}
    assert found["knowledge_asset"] == {ids["asset"]}
    assert found["plugin_manifest"] == {
        ids["plugin"],
        ids["cfg_plugin"],
        ids["calendar"],
        ids["rt_manifest"],
        ids["rt_calendar"],
    }
    assert found["notification_channel"] == {ids["channel"], ids["notify"], ids["rt_channel"]}
    assert found["data_egress_policy"] == {ids["egress"], ids["field_egress"]}
    assert units == {ids["unit"]} and persons == {ids["person"]}

    owners: dict[UUID, UUID | None] = {value: T1 for value in ids.values()}
    people = {ids["person"]: (T1,)}
    check_blueprint(Guard(Fake(owners, people)), T1, blueprint)  # type: ignore[arg-type]
    owners[ids["egress"]] = None  # platform-scope egress policy is shared
    check_blueprint(Guard(Fake(owners, people)), T1, blueprint)  # type: ignore[arg-type]
    for name in (
        "source",
        "capability",
        "service",
        "asset",
        "plugin",
        "channel",
        "field_egress",
        "rt_manifest",
        "node_service",
        "unit",
    ):
        other = dict(owners)
        other[ids[name]] = T2
        with pytest.raises(CrossTenantReferenceError):
            check_blueprint(Guard(Fake(other, people)), T1, blueprint)  # type: ignore[arg-type]
    with pytest.raises(CrossTenantReferenceError):
        check_blueprint(Guard(Fake(owners, {ids["person"]: (T2,)})), T1, blueprint)  # type: ignore[arg-type]


def test_replace_subject_policies_guard_rejects_foreign_people_and_units() -> None:
    from types import SimpleNamespace

    from agent_platform_api.authorization.application import AccessApplication

    business, person, unit = uuid4(), uuid4(), uuid4()
    app = AccessApplication.__new__(AccessApplication)
    app.references = Guard(Fake({business: T1, unit: T1}, {person: (T1,)}))
    rows = (
        {"subject": {"kind": "person", "user_ids": [str(person)]}},
        {"subject": {"kind": "org_unit", "unit_ids": [str(unit)]}},
    )
    app._require_subject_tenant(business, rows)
    app.references = Guard(Fake({business: T1, unit: T2}, {person: (T1,)}))
    with pytest.raises(CrossTenantReferenceError):
        app._require_subject_tenant(business, rows)
    app.references = Guard(Fake({business: T1, unit: T1}, {person: (T2,)}))
    with pytest.raises(CrossTenantReferenceError):
        app._require_subject_tenant(business, rows)
    assert SimpleNamespace  # keep import used


def test_agent_assembly_and_entry_guards() -> None:
    from types import SimpleNamespace

    from agent_platform_api.agent.assembly import AgentAssemblyService
    from agent_platform_api.agent.entry import AgentRuntimeAdministration
    from agent_platform_api.agent.entry_domain import AgentEntryPolicy

    publication, asset, agent, person, unit = (uuid4() for _ in range(5))
    config = SimpleNamespace(
        publication_ids=(publication,), extra_knowledge=(SimpleNamespace(resource_id=asset),)
    )
    service = AgentAssemblyService.__new__(AgentAssemblyService)
    service.references = Guard(Fake({publication: T1, asset: T1}, {}))
    service._require_tenant(T1, config)  # type: ignore[arg-type]
    for foreign in (publication, asset):
        service.references = Guard(Fake({publication: T1, asset: T1, foreign: T2}, {}))
        with pytest.raises(CrossTenantReferenceError):
            service._require_tenant(T1, config)  # type: ignore[arg-type]

    admin = AgentRuntimeAdministration.__new__(AgentRuntimeAdministration)
    from agent_platform_api.agent.entry_domain import SubjectEntrySelector
    from agent_platform_api.business.domain import SubjectOrgUnit

    access = SubjectEntrySelector(
        subjects=(SubjectOrgUnit(kind="org_unit", unit_ids=(unit,), include_descendants=True),)
    )
    policy = AgentEntryPolicy.model_construct(test_audience_user_ids=(person,), access=access)
    admin.references = Guard(Fake({agent: T1, unit: T1}, {person: (T1,)}))
    admin._require_tenant(agent, policy)
    admin.references = Guard(Fake({agent: T1, unit: T2}, {person: (T1,)}))
    with pytest.raises(CrossTenantReferenceError):
        admin._require_tenant(agent, policy)
    admin.references = Guard(Fake({agent: T1, unit: T1}, {person: (T2,)}))
    with pytest.raises(CrossTenantReferenceError):
        admin._require_tenant(agent, policy)


def test_all_tenant_administrators_satisfy_person_references_without_membership() -> None:
    admin, ordinary, foreign = uuid4(), uuid4(), uuid4()
    guard = Guard(Fake({}, {foreign: (T2,)}, admins={admin}))
    guard.persons(T1, {admin})
    guard.persons(T2, {admin})
    for person in (ordinary, foreign):
        with pytest.raises(CrossTenantReferenceError):
            guard.persons(T1, {person})


def test_extractor_covers_every_person_and_unit_field_of_the_blueprint() -> None:
    from types import SimpleNamespace

    from agent_platform_api.business.tenant_references import blueprint_references

    designated, selected, scope_person, notify_person, authz_person = (uuid4() for _ in range(5))
    scope_unit, notify_unit, filter_unit, authz_unit = (uuid4() for _ in range(4))
    data = {
        "requirements": [],
        "bindings": [],
        "fields": [],
        "runtime_definition": {
            "human_tasks": [
                {
                    "node_id": "a",
                    "assignment": {
                        "mode": "designated",
                        "user_ids": [str(designated)],
                        "scope": {
                            "organization_unit_ids": [str(filter_unit)],
                            "subjects": [
                                {"kind": "person", "user_ids": [str(scope_person)]},
                                {"kind": "org_unit", "unit_ids": [str(scope_unit)]},
                            ],
                        },
                        "selections": [{"rule_id": str(uuid4()), "user_id": str(selected)}],
                    },
                    "actions": [
                        {
                            "action": "transfer",
                            "target_scope": {
                                "subjects": [{"kind": "person", "user_ids": [str(authz_person)]}]
                            },
                        }
                    ],
                    "completion_notification": {
                        "enabled": True,
                        "recipients": [
                            {"kind": "person", "user_ids": [str(notify_person)]},
                            {"kind": "org_unit", "unit_ids": [str(notify_unit)]},
                        ],
                    },
                }
            ]
        },
        "capabilities": [
            {
                "authorization_requirement": {
                    "any_of_subjects": [{"kind": "org_unit", "unit_ids": [str(authz_unit)]}]
                }
            }
        ],
    }
    _found, units, persons = blueprint_references(
        SimpleNamespace(model_dump=lambda mode=None: data)
    )  # type: ignore[arg-type]
    assert persons == {designated, selected, scope_person, notify_person, authz_person}
    assert units == {scope_unit, notify_unit, filter_unit, authz_unit}


def test_starting_an_analyst_conversation_needs_one_organization_under_all_tenants() -> None:
    """analyst.start creates the Business through business_repository, which asks creation_tenant()."""
    import inspect

    from agent_platform_api.persistence import business_repository

    assert "creation_tenant()" in inspect.getsource(business_repository)
    admin_all_tenants_two_orgs = TenantView(None, None, None)
    with tenant_view(admin_all_tenants_two_orgs):
        with pytest.raises(TenantSelectionRequiredError):
            creation_tenant()
    with tenant_view(TenantView(None, None, T1)):  # the platform has exactly one organization
        assert creation_tenant() == T1
    with tenant_view(TenantView(None, T2, None)):  # a concrete organization is selected
        assert creation_tenant() == T2
