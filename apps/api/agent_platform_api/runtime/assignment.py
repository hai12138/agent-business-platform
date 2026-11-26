from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from agent_platform_api.authorization.domain import MembershipFacts, PrincipalFacts, SubjectKind
from agent_platform_api.business.domain import (
    HumanScope,
    Rule,
    SubjectOrgUnit,
    SubjectPerson,
    SubjectUnitLeader,
    TaskAssignment,
)

from .domain import FieldValue
from .rules import evaluate_rule


@dataclass(frozen=True)
class AssignmentResolution:
    state: Literal["assigned", "unclaimed", "intervention_required"]
    user_ids: tuple[UUID, ...] = ()
    reason: str | None = None


@dataclass(frozen=True)
class SubjectContext:
    """Instance-relative leader chains (nearest leader first) for `unit_leader` subjects."""

    applicant_leaders: tuple[UUID, ...] = ()
    previous_leaders: tuple[tuple[UUID, ...], ...] = ()


def _in_window(membership: MembershipFacts, at: datetime) -> bool:
    return (
        membership.enabled
        and membership.active
        and (membership.effective_from is None or membership.effective_from <= at)
        and (membership.effective_to is None or at < membership.effective_to)
    )


def subject_matches(
    principal: PrincipalFacts,
    subject: SubjectPerson | SubjectOrgUnit | SubjectUnitLeader,
    at: datetime,
    context: SubjectContext | None,
) -> bool:
    if isinstance(subject, SubjectPerson):
        return principal.subject.id in subject.user_ids
    if isinstance(subject, SubjectOrgUnit):
        wanted = set(subject.unit_ids)
        return any(
            _in_window(membership, at)
            and (
                membership.unit_id in wanted
                or (subject.include_descendants and bool(wanted & set(membership.ancestor_ids)))
            )
            for membership in principal.memberships
        )
    if context is None:
        return False
    chains = (
        (context.applicant_leaders,) if subject.of == "applicant" else context.previous_leaders
    )
    return any(
        len(chain) > subject.levels and chain[subject.levels] == principal.subject.id
        for chain in chains
    )


def scope_matches(
    principal: PrincipalFacts,
    scope: HumanScope,
    at: datetime,
    context: SubjectContext | None = None,
) -> bool:
    """Role (with its optional unit filter) OR any subject; the single scope predicate."""
    if scope.role_ids and set(principal.business_roles) & set(scope.role_ids):
        if not scope.organization_unit_ids:
            return True
        if any(
            _in_window(membership, at) and membership.unit_id in scope.organization_unit_ids
            for membership in principal.memberships
        ):
            return True
    return any(subject_matches(principal, s, at, context) for s in scope.subjects)


def in_human_scope(
    principal: PrincipalFacts,
    scope: HumanScope,
    at: datetime,
    context: SubjectContext | None = None,
) -> bool:
    return scope_matches(principal, scope, at, context)


def may_handle(
    principal: PrincipalFacts,
    role: UUID | None,
    scope: HumanScope | None,
    at: datetime,
    context: SubjectContext | None = None,
) -> bool:
    """Authority to act on a node: its confirmed role, or a matching assignment subject."""
    if role is not None and role in principal.business_roles:
        return True
    if role is None and scope is None:
        return True  # explicitly designated person or applicant; the task relation is checked apart
    return scope is not None and bool(scope.subjects) and scope_matches(
        principal, scope, at, context
    )


def resolve_assignment(
    assignment: TaskAssignment,
    rules: tuple[Rule, ...],
    fields: Mapping[str, FieldValue],
    principals: tuple[PrincipalFacts, ...],
    authorized_user_ids: frozenset[UUID],
    *,
    evaluated_at: datetime | None = None,
    context: SubjectContext | None = None,
) -> AssignmentResolution:
    """Current facts AND separately evaluated action permission; selectors never grant access."""
    at = evaluated_at or datetime.now(UTC)
    if at.tzinfo is None:
        return AssignmentResolution("intervention_required", reason="invalid_evaluation_time")
    eligible = {
        principal.subject.id
        for principal in principals
        if principal.subject.kind is SubjectKind.HUMAN
        and principal.enabled
        and principal.facts_complete
        and principal.subject.id in authorized_user_ids
        and (assignment.scope is None or scope_matches(principal, assignment.scope, at, context))
    }
    selected = assignment.user_ids
    if assignment.mode == "rule_based":
        by_id = {rule.id: rule for rule in rules}
        matches: list[UUID] = []
        for selection in assignment.selections or ():
            rule = by_id.get(selection.rule_id)
            result = evaluate_rule(rule, fields) if rule else None
            if result is None:
                return AssignmentResolution(
                    "intervention_required", reason="assignment_rule_unresolved"
                )
            if result:
                matches.append(selection.user_id)
        if len(matches) != 1:
            return AssignmentResolution(
                "intervention_required", reason="assignment_rule_not_unique"
            )
        selected = tuple(matches)
    if assignment.mode == "pool":
        selected = tuple(sorted(eligible))
    if (
        assignment.mode in ("designated", "rule_based", "multi_person")
        and not set(selected) <= eligible
    ):
        return AssignmentResolution("intervention_required", reason="required_human_unavailable")
    selected = tuple(user for user in selected if user in eligible)
    if not selected:
        return AssignmentResolution("intervention_required", reason="no_eligible_human")
    return AssignmentResolution("unclaimed" if assignment.mode == "pool" else "assigned", selected)
