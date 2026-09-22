from collections.abc import Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from uuid import UUID

from agent_platform_api.authorization.domain import PrincipalFacts, SubjectKind
from agent_platform_api.business.domain import HumanScope, Rule, TaskAssignment

from .domain import FieldValue
from .rules import evaluate_rule


@dataclass(frozen=True)
class AssignmentResolution:
    state: Literal["assigned", "unclaimed", "intervention_required"]
    user_ids: tuple[UUID, ...] = ()
    reason: str | None = None


def in_human_scope(principal: PrincipalFacts, scope: HumanScope, at: datetime) -> bool:
    if not set(principal.business_roles) & set(scope.role_ids):
        return False
    if not scope.organization_unit_ids:
        return True
    return any(
        membership.enabled
        and membership.active
        and membership.unit_id in scope.organization_unit_ids
        and (membership.effective_from is None or membership.effective_from <= at)
        and (membership.effective_to is None or at < membership.effective_to)
        for membership in principal.memberships
    )


def resolve_assignment(
    assignment: TaskAssignment,
    rules: tuple[Rule, ...],
    fields: Mapping[str, FieldValue],
    principals: tuple[PrincipalFacts, ...],
    authorized_user_ids: frozenset[UUID],
    *,
    evaluated_at: datetime | None = None,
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
        and (assignment.scope is None or in_human_scope(principal, assignment.scope, at))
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
