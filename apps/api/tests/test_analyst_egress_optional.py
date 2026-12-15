# ruff: noqa: E501
"""CR-EGRESS-BUSINESS-OPTIONAL: lower scopes may only tighten; a missing Business rule inherits."""

from __future__ import annotations

from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import pytest

from agent_platform_api.capability.egress import (
    AnalystEgressRequest,
    EgressPolicy,
    decide_analyst_egress,
    is_auto_business_policy,
)

BUSINESS, MIMO, DEEPSEEK = uuid4(), uuid4(), uuid4()


def platform(
    *destinations: UUID, classes: tuple[str, ...] = ("Public", "Internal"), **kw: object
) -> EgressPolicy:
    return EgressPolicy(
        id=uuid4(), revision=5, scope="platform", environment="TEST",
        destinations=destinations, classifications=classes, **kw,
    )  # type: ignore[arg-type]  # fmt: skip


def business(*destinations: UUID, **kw: object) -> EgressPolicy:
    values: dict[str, object] = {
        "id": uuid4(), "revision": 1, "scope": "business", "business_id": BUSINESS,
        "environment": "TEST", "destinations": destinations, "classifications": ("Public",),
    }  # fmt: skip
    values.update(kw)
    return EgressPolicy(**values)  # type: ignore[arg-type]


def auto(destination: UUID, **kw: object) -> EgressPolicy:
    return business(
        destination, id=uuid5(NAMESPACE_URL, f"s6-dsh-core:{destination}:{BUSINESS}"), **kw
    )


def decide(destination: UUID, *policies: EgressPolicy, optional: bool = True) -> tuple[bool, str]:
    result = decide_analyst_egress(
        AnalystEgressRequest(business_id=BUSINESS, destination_id=destination, classifications=("Public",)),
        policies,
        business_optional=optional,
    )  # fmt: skip
    return result.allowed, result.code


def test_without_a_business_rule_the_platform_rule_decides() -> None:
    assert decide(MIMO, platform(MIMO, DEEPSEEK)) == (True, "allowed")
    assert decide(MIMO, platform(DEEPSEEK)) == (False, "egress_restricted")
    assert decide(MIMO) == (False, "missing_mandatory_policy")  # the platform allow stays mandatory


def test_the_previous_strict_rule_is_still_the_default_for_other_callers() -> None:
    assert decide(MIMO, platform(MIMO), optional=False) == (False, "missing_mandatory_policy")
    assert decide(MIMO, platform(MIMO), business(MIMO), optional=False) == (True, "allowed")


def test_an_explicit_business_rule_still_tightens_and_a_deny_still_wins() -> None:
    assert decide(MIMO, platform(MIMO, DEEPSEEK), business(MIMO)) == (True, "allowed")
    assert decide(DEEPSEEK, platform(MIMO, DEEPSEEK), business(MIMO)) == (
        False,
        "egress_restricted",
    )
    assert decide(MIMO, platform(MIMO), business(MIMO, effect="deny")) == (False, "explicit_deny")
    assert decide(MIMO, platform(MIMO), business(MIMO, enabled=False)) == (False, "policy_disabled")
    assert decide(MIMO, platform(MIMO), business(MIMO, classifications=("Internal",))) == (
        False,
        "egress_restricted",
    )


def test_the_old_auto_rule_for_mimo_no_longer_blocks_deepseek() -> None:
    rows = (platform(MIMO, DEEPSEEK), auto(MIMO))
    assert is_auto_business_policy(rows[1])
    assert decide(DEEPSEEK, *rows) == (True, "allowed")
    assert decide(MIMO, *rows) == (True, "allowed")


@pytest.mark.parametrize(
    ("edit", "deepseek_allowed"),
    [
        ({"revision": 2}, False),
        ({"classifications": ("Public", "Internal")}, False),
        ({"enabled": False}, False),
        ({"effect": "deny"}, True),  # a deny for mimo says nothing about DeepSeek
        ({"destinations": (MIMO, DEEPSEEK)}, True),
    ],
)
def test_an_edited_auto_rule_is_the_users_and_keeps_applying(
    edit: dict[str, object], deepseek_allowed: bool
) -> None:
    edited = auto(MIMO, **edit)
    assert not is_auto_business_policy(edited)
    assert decide(DEEPSEEK, platform(MIMO, DEEPSEEK), edited)[0] is deepseek_allowed


def test_a_rule_with_another_id_is_never_taken_for_an_auto_rule() -> None:
    assert not is_auto_business_policy(business(MIMO))
    assert not is_auto_business_policy(platform(MIMO))
    assert not is_auto_business_policy(
        business(MIMO, id=uuid5(NAMESPACE_URL, f"s6-dsh-core:{MIMO}:{uuid4()}"))
    )
