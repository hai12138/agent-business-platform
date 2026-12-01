# ruff: noqa: E501
"""Default process participation grants (stage C1): who is allowed without configured policies."""

from __future__ import annotations

from uuid import uuid4

from test_tenant_authorization import FakeResolver, decide, policy, principal

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    HumanTaskFacts,
    PermissionDomain,
    ResourceFacts,
    Subject,
    SubjectKind,
    TaskActorRelation,
)

MANAGES_TENANCY = True
T1, T2 = uuid4(), uuid4()
BUSINESS, VERSION = uuid4(), uuid4()
RESOLVER = FakeResolver({BUSINESS: T1})


def outcome(who, action, resource, resolver=RESOLVER, policies=()):  # type: ignore[no-untyped-def]
    result = decide(who, action, resource, resolver, policies)
    return result.decision, result.decision_code


def facts(kind: str, **kwargs):  # type: ignore[no-untyped-def]
    return ResourceFacts(
        kind,
        PermissionDomain.BUSINESS,
        uuid4(),
        "TEST",
        business_id=BUSINESS,
        business_version_id=VERSION,
        **kwargs,
    )


def task(who, *relations, **kwargs):  # type: ignore[no-untyped-def]
    return facts(
        "human_task",
        human_task=HumanTaskFacts(
            tuple(relations), applicant=Subject(uuid4(), SubjectKind.HUMAN), **kwargs
        ),
    )


ALLOW, DENY = DecisionEffect.ALLOW, DecisionEffect.DENY


def test_related_member_is_granted_every_task_action_but_an_unrelated_one_is_not() -> None:
    member = principal(T1)
    assigned = task(member, TaskActorRelation.ASSIGNEE, assignee=member.subject)
    for action in ("read", "claim", "complete"):
        assert outcome(member, action, assigned) == (ALLOW, "task_participant")
    unrelated = task(
        member, TaskActorRelation.ASSIGNEE, assignee=Subject(uuid4(), SubjectKind.HUMAN)
    )
    assert outcome(member, "complete", unrelated) == (DENY, "task_relationship_denied")
    candidate = task(
        member, TaskActorRelation.CANDIDATE_USER, candidate_user_ids=(member.subject.id,)
    )
    assert outcome(member, "claim", candidate) == (ALLOW, "task_participant")


def test_self_approval_rule_still_wins_over_the_task_grant() -> None:
    member = principal(T1)
    own = task(
        member,
        TaskActorRelation.ASSIGNEE,
        assignee=member.subject,
        forbid_self_approval=True,
    )
    own = ResourceFacts(
        own.resource_type,
        own.domain,
        own.id,
        own.environment,
        business_id=BUSINESS,
        business_version_id=VERSION,
        human_task=HumanTaskFacts(
            (TaskActorRelation.ASSIGNEE,),
            assignee=member.subject,
            applicant=member.subject,
            forbid_self_approval=True,
        ),
    )
    assert outcome(member, "approve", own) == (DENY, "self_approval_denied")


def test_instance_read_is_granted_to_the_applicant_and_participants_only() -> None:
    member, other = principal(T1), Subject(uuid4(), SubjectKind.HUMAN)
    own = facts("business_resource", owner=member.subject)
    assert outcome(member, "read", own) == (ALLOW, "process_participant")
    handled = facts("business_resource", owner=other, participant_ids=(other.id, member.subject.id))
    assert outcome(member, "read", handled) == (ALLOW, "process_participant")
    candidate_only = facts("business_resource", owner=other, participant_ids=(other.id,))
    assert outcome(member, "read", candidate_only) == (DENY, "no_matching_allow")
    assert (
        outcome(member, "execute", facts("business_resource", owner=other))[1]
        != "process_participant"
    )


def test_start_is_open_to_tenant_members_unless_the_business_scopes_initiators() -> None:
    member = principal(T1)
    assert outcome(member, "execute", facts("business_resource", owner=member.subject)) == (
        ALLOW,
        "process_initiator",
    )
    inside = facts("business_resource", owner=member.subject, initiator_allowed=True)
    assert outcome(member, "execute", inside) == (ALLOW, "process_initiator")
    outside = facts("business_resource", owner=member.subject, initiator_allowed=False)
    assert outcome(member, "execute", outside) == (DENY, "no_matching_allow")


def test_capability_and_attachment_grants() -> None:
    member = principal(T1)
    assert outcome(member, "query", facts("business_capability")) == (ALLOW, "tenant_capability")
    mine = facts("business_attachment", owner=member.subject)
    assert outcome(member, "read", mine) == (ALLOW, "process_participant")
    stranger = facts("business_attachment", owner=Subject(uuid4(), SubjectKind.HUMAN))
    assert outcome(member, "read", stranger) == (DENY, "no_matching_allow")


def test_other_tenant_unconfigured_resolver_and_explicit_deny_get_no_grant() -> None:
    member = principal(T1)
    own = facts("business_resource", owner=member.subject)
    assert outcome(member, "read", own, FakeResolver({BUSINESS: T2}))[1] == "tenant_mismatch"
    assert outcome(member, "read", own, None) == (DENY, "no_matching_allow")
    denied = outcome(
        member,
        "read",
        own,
        policies=(policy("business_resource", "read", DecisionEffect.DENY),),
    )
    assert denied[0] is DENY
    assert outcome(principal(), "read", own)[0] is DENY  # not a member of any tenant


def test_unlisted_business_types_stay_denied() -> None:
    member = principal(T1)
    assert (
        outcome(member, "read", facts("business_policy_management", owner=member.subject))[0]
        is DENY
    )
