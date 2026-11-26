# ruff: noqa: E501, ANN
from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.authorization.casbin_adapter import CasbinAuthorizationEngine
from agent_platform_api.authorization.domain import (
    AuthorizationContext,
    DataScope,
    DecisionEffect,
    MembershipFacts,
    PermissionDomain,
    PermissionPolicy,
    PrincipalFacts,
    ResourceFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.business.domain import (
    CapabilityAuthorizationRequirement,
    HumanScope,
    SubjectOrgUnit,
    SubjectPerson,
    SubjectUnitLeader,
    TaskAssignment,
)
from agent_platform_api.runtime.assignment import (
    SubjectContext,
    may_handle,
    resolve_assignment,
    scope_matches,
)
from agent_platform_api.runtime.queries import visible_own_fields
from agent_platform_api.runtime.query_models import RuntimeField

NOW = datetime.now(UTC)
UNIT, CHILD = uuid4(), uuid4()


def principal(user=None, *, roles=(), unit=None, ancestors=()) -> PrincipalFacts:
    memberships = ()
    if unit is not None:
        memberships = (MembershipFacts(uuid4(), unit, tuple(ancestors)),)
    return PrincipalFacts(
        Subject(user or uuid4(), SubjectKind.HUMAN),
        enabled=True,
        business_roles=tuple(roles),
        memberships=memberships,
    )


def test_scopes_serialize_without_new_fields_and_validate_role_or_subject() -> None:
    role = uuid4()
    legacy = HumanScope(role_ids=(role,))
    assert legacy.model_dump(mode="json") == {
        "role_ids": [str(role)],
        "organization_unit_ids": [],
    }
    only_subject = HumanScope(subjects=(SubjectPerson(kind="person", user_ids=(uuid4(),)),))
    assert "role_ids" not in only_subject.model_dump(mode="json")
    with pytest.raises(ValidationError):
        HumanScope()
    with pytest.raises(ValidationError):
        HumanScope(
            subjects=(SubjectOrgUnit(kind="org_unit", unit_ids=(UNIT,), include_descendants=True),),
            organization_unit_ids=(UNIT,),
        )
    with pytest.raises(ValidationError):
        SubjectPerson(kind="person", user_ids=(uuid4(), uuid4())[:0])
    with pytest.raises(ValidationError):
        SubjectUnitLeader(kind="unit_leader", of="applicant", levels=4)


def test_capability_requirement_accepts_subjects_without_roles_and_stays_stable() -> None:
    requirement: dict[str, Any] = {
        "resource_type": "business_capability",
        "action": "query",
        "scope": "all",
    }
    with pytest.raises(ValidationError):
        CapabilityAuthorizationRequirement.model_validate(requirement)
    value = CapabilityAuthorizationRequirement.model_validate(
        {**requirement, "any_of_subjects": [{"kind": "person", "user_ids": [str(uuid4())]}]}
    )
    assert "any_of_roles" not in value.model_dump(mode="json")
    with pytest.raises(ValidationError):
        CapabilityAuthorizationRequirement.model_validate(
            {**requirement, "any_of_subjects": [{"kind": "unit_leader", "of": "applicant"}]}
        )


def test_scope_matches_each_subject_kind_and_role_or_subject() -> None:
    person, role = uuid4(), uuid4()
    unit_scope = HumanScope(
        subjects=(SubjectOrgUnit(kind="org_unit", unit_ids=(UNIT,), include_descendants=True),)
    )
    assert scope_matches(principal(unit=CHILD, ancestors=(UNIT,)), unit_scope, NOW)
    assert scope_matches(principal(unit=UNIT), unit_scope, NOW)
    assert not scope_matches(principal(unit=uuid4()), unit_scope, NOW)
    flat = HumanScope(
        subjects=(SubjectOrgUnit(kind="org_unit", unit_ids=(UNIT,), include_descendants=False),)
    )
    assert not scope_matches(principal(unit=CHILD, ancestors=(UNIT,)), flat, NOW)
    both = HumanScope(role_ids=(role,), subjects=(SubjectPerson(kind="person", user_ids=(person,)),))
    assert scope_matches(principal(person), both, NOW)
    assert scope_matches(principal(roles=(role,)), both, NOW)
    assert not scope_matches(principal(), both, NOW)
    ended = PrincipalFacts(
        Subject(uuid4(), SubjectKind.HUMAN),
        enabled=True,
        memberships=(
            MembershipFacts(uuid4(), UNIT, (), effective_to=NOW - timedelta(days=1)),
        ),
    )
    assert not scope_matches(ended, unit_scope, NOW)


def test_unit_leader_subject_uses_the_instance_context_and_levels() -> None:
    boss, grand = uuid4(), uuid4()
    context = SubjectContext(applicant_leaders=(boss, grand))
    own = HumanScope(subjects=(SubjectUnitLeader(kind="unit_leader", of="applicant", levels=0),))
    up = HumanScope(subjects=(SubjectUnitLeader(kind="unit_leader", of="applicant", levels=1),))
    assert scope_matches(principal(boss), own, NOW, context)
    assert not scope_matches(principal(boss), up, NOW, context)
    assert scope_matches(principal(grand), up, NOW, context)
    assert not scope_matches(principal(boss), own, NOW, None)
    prev = HumanScope(subjects=(SubjectUnitLeader(kind="unit_leader", of="previous_handler"),))
    assert scope_matches(principal(grand), prev, NOW, SubjectContext(previous_leaders=((grand,),)))


def test_may_handle_prefers_the_node_role_and_falls_back_to_subjects() -> None:
    role, person = uuid4(), uuid4()
    scope = HumanScope(subjects=(SubjectPerson(kind="person", user_ids=(person,)),))
    assert may_handle(principal(roles=(role,)), role, scope, NOW)
    assert may_handle(principal(person), None, scope, NOW)
    assert not may_handle(principal(), None, scope, NOW)
    assert not may_handle(principal(person), None, HumanScope(role_ids=(role,)), NOW)


def test_pool_assignment_resolves_subject_candidates() -> None:
    zhang, other = uuid4(), uuid4()
    scope = HumanScope(
        subjects=(SubjectOrgUnit(kind="org_unit", unit_ids=(UNIT,), include_descendants=True),)
    )
    assignment = TaskAssignment(mode="pool", user_ids=(), scope=scope)
    members = principal(zhang, unit=CHILD, ancestors=(UNIT,))
    outsider = principal(other)
    result = resolve_assignment(
        assignment, (), {}, (members, outsider), frozenset({zhang, other}), evaluated_at=NOW
    )
    assert result.user_ids == (zhang,)


def policy(effect: DecisionEffect, subject: dict[str, Any], scope=DataScope.ALL) -> PermissionPolicy:
    pid = uuid4()
    return PermissionPolicy(
        id=pid,
        role_id=pid,
        domain=PermissionDomain.BUSINESS,
        action="read",
        resource_type="business_instance",
        effect=effect,
        scope=scope,
        environment="TEST",
        business_id=BUSINESS,
        subject=subject,
        field_scope="own_nodes",
    )


BUSINESS = uuid4()


def verdict(who: PrincipalFacts, policies, participants=()) -> DecisionEffect:
    resource = ResourceFacts(
        "business_instance",
        PermissionDomain.BUSINESS,
        environment="TEST",
        business_id=BUSINESS,
        participant_ids=tuple(participants),
    )
    context = AuthorizationContext(who, "read", resource, evaluated_at=NOW)
    return CasbinAuthorizationEngine().evaluate(context, tuple(policies)).decision


def test_engine_evaluates_subject_policies_with_deny_precedence_and_participant_scope() -> None:
    zhang = principal(unit=CHILD, ancestors=(UNIT,))
    unit_subject = {"kind": "org_unit", "unit_ids": [str(UNIT)], "include_descendants": True}
    person_subject = {"kind": "person", "user_ids": [str(zhang.subject.id)]}
    allow = policy(DecisionEffect.ALLOW, unit_subject)
    deny = policy(DecisionEffect.DENY, person_subject)
    assert verdict(zhang, [allow]) is DecisionEffect.ALLOW
    assert verdict(principal(), [allow]) is DecisionEffect.DENY
    assert verdict(zhang, [allow, deny]) is DecisionEffect.DENY
    scoped = replace(policy(DecisionEffect.ALLOW, person_subject), participant_only=True)
    assert verdict(zhang, [scoped]) is DecisionEffect.DENY
    assert verdict(zhang, [scoped], participants=(zhang.subject.id,)) is DecisionEffect.ALLOW


def test_own_nodes_field_scope_keeps_only_handled_node_fields() -> None:
    from test_node_notification_blueprint import base_dump

    from agent_platform_api.business.domain import Blueprint

    blueprint = Blueprint.model_validate(base_dump())
    tasks = blueprint.runtime_definition.human_tasks
    fields = tuple(
        RuntimeField.model_construct(id=f, label="x", section="s") for t in tasks for f in t.editable_field_ids
    )
    if not fields:
        pytest.skip("fixture has no editable fields")
    first = tasks[0]
    kept = visible_own_fields(blueprint, fields, frozenset({first.node_id}), applicant=False)
    assert {f.id for f in kept} == set(first.editable_field_ids)
    assert visible_own_fields(blueprint, fields, frozenset(), applicant=False) == ()



def test_human_node_without_role_requirement_is_ready_by_applicant_user_or_subject() -> None:
    from test_node_notification_blueprint import base_dump

    from agent_platform_api.business.domain import Blueprint
    from agent_platform_api.business.readiness import evaluate
    from agent_platform_api.business.resources import ResourceResolver, StaticResourceCatalog

    def node_state(assignment: dict[str, Any], keep_requirement: bool) -> str:
        data = base_dump()
        task = data["runtime_definition"]["human_tasks"][0]
        task["assignment"] = assignment
        if not keep_requirement:
            data["requirements"] = [r for r in data["requirements"] if r["kind"] != "business_role"]
            data["bindings"] = [b for b in data["bindings"] if b.get("requirement_id") in {r["id"] for r in data["requirements"]}]
        result = evaluate(Blueprint.model_validate(data), ResourceResolver(StaticResourceCatalog(())))
        return next(f.state for f in result.facts if f.key == f"node/{task['node_id']}/role")

    unit = {"kind": "org_unit", "unit_ids": [str(UNIT)], "include_descendants": True}
    assert node_state({"mode": "pool", "user_ids": [], "scope": {"subjects": [unit]}}, False) == "Confirmed"
    assert node_state({"mode": "designated", "user_ids": [], "applicant": True}, False) == "Confirmed"
    assert node_state({"mode": "designated", "user_ids": [str(uuid4())]}, False) == "Confirmed"
    assert node_state({"mode": "pool", "user_ids": [], "scope": {"role_ids": [str(uuid4())]}}, False) == "NeedsConfirmation"


def test_designated_assignment_without_role_or_scope_may_handle() -> None:
    assert may_handle(principal(), None, None, NOW)
    assert not may_handle(principal(), uuid4(), None, NOW)
