from datetime import UTC, datetime, timedelta
from uuid import uuid4

from agent_platform_api.authorization.domain import (
    MembershipFacts,
    PrincipalFacts,
    Subject,
    SubjectKind,
)
from agent_platform_api.business.domain import (
    AssignmentSelection,
    Condition,
    HumanScope,
    Rule,
    TaskAssignment,
)
from agent_platform_api.runtime.assignment import resolve_assignment


def test_designated_assignment_needs_current_human_and_independent_permission() -> None:
    user = uuid4()
    assignment = TaskAssignment(mode="designated", user_ids=(user,))
    human = PrincipalFacts(Subject(user, SubjectKind.HUMAN), True)
    resolved = resolve_assignment(assignment, (), {}, (human,), frozenset({user}))
    assert resolved.state == "assigned" and resolved.user_ids == (user,)
    assert (
        resolve_assignment(assignment, (), {}, (human,), frozenset()).state
        == "intervention_required"
    )
    for invalid in (
        PrincipalFacts(Subject(user, SubjectKind.HUMAN), False),
        PrincipalFacts(Subject(user, SubjectKind.HUMAN), True, facts_complete=False),
        PrincipalFacts(Subject(user, SubjectKind.SERVICE), True),
    ):
        assert (
            resolve_assignment(assignment, (), {}, (invalid,), frozenset({user})).state
            == "intervention_required"
        )


def test_rule_assignment_requires_one_match_and_does_not_choose_first_or_admin_fallback() -> None:
    field, user, other = uuid4(), uuid4(), uuid4()
    first = Rule(
        id=uuid4(),
        name="Low",
        group="assignment",
        decision="select",
        conditions=(Condition(field_id=field, operator="lte", value=10),),
    )
    second = Rule(
        id=uuid4(),
        name="High",
        group="assignment",
        decision="select",
        conditions=(Condition(field_id=field, operator="gte", value=10),),
    )
    assignment = TaskAssignment(
        mode="rule_based",
        user_ids=(),
        selections=(
            AssignmentSelection(rule_id=first.id, user_id=user),
            AssignmentSelection(rule_id=second.id, user_id=other),
        ),
    )
    humans = tuple(
        PrincipalFacts(Subject(value, SubjectKind.HUMAN), True) for value in (user, other)
    )
    for number, expected in ((5, (user,)), (15, (other,)), (10, ())):
        result = resolve_assignment(
            assignment, (first, second), {str(field): number}, humans, frozenset({user, other})
        )
        assert result.user_ids == expected
        assert result.state == ("assigned" if expected else "intervention_required")
    for fields in ({}, {str(field): True}, {str(field): "5"}):
        assert (
            resolve_assignment(
                assignment, (first, second), fields, humans, frozenset({user, other})
            ).state
            == "intervention_required"
        )


def test_pool_scope_intersects_role_current_membership_and_explicit_authority() -> None:
    user, role, unit, organization = uuid4(), uuid4(), uuid4(), uuid4()
    assignment = TaskAssignment(
        mode="pool", user_ids=(), scope=HumanScope(role_ids=(role,), organization_unit_ids=(unit,))
    )
    now = datetime.now(UTC)
    active = MembershipFacts(
        organization,
        unit,
        (unit,),
        effective_from=now - timedelta(days=1),
        effective_to=now + timedelta(days=1),
    )
    human = PrincipalFacts(
        Subject(user, SubjectKind.HUMAN), True, business_roles=(role,), memberships=(active,)
    )
    result = resolve_assignment(assignment, (), {}, (human,), frozenset({user}), evaluated_at=now)
    assert result.state == "unclaimed" and result.user_ids == (user,)
    for member in (
        MembershipFacts(organization, unit, (unit,), enabled=False),
        MembershipFacts(organization, unit, (unit,), active=False),
        MembershipFacts(organization, unit, (unit,), effective_to=now),
    ):
        changed = PrincipalFacts(human.subject, True, business_roles=(role,), memberships=(member,))
        assert (
            resolve_assignment(
                assignment, (), {}, (changed,), frozenset({user}), evaluated_at=now
            ).state
            == "intervention_required"
        )
    assert (
        resolve_assignment(assignment, (), {}, (human,), frozenset(), evaluated_at=now).state
        == "intervention_required"
    )


def test_required_participants_cannot_be_silently_removed() -> None:
    first, second = uuid4(), uuid4()
    humans = (
        PrincipalFacts(Subject(first, SubjectKind.HUMAN), True),
        PrincipalFacts(Subject(second, SubjectKind.HUMAN), False),
    )
    all_required = TaskAssignment(mode="multi_person", user_ids=(first, second))
    any_one = TaskAssignment(mode="any_one", user_ids=(first, second))
    assert (
        resolve_assignment(all_required, (), {}, humans, frozenset({first, second})).state
        == "intervention_required"
    )
    result = resolve_assignment(any_one, (), {}, humans, frozenset({first, second}))
    assert result.state == "assigned" and result.user_ids == (first,)
