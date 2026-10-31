from uuid import uuid4

import pytest

from agent_platform_api.capability.egress import (
    AnalystEgressRequest,
    EgressPolicy,
    decide_analyst_egress,
)


@pytest.mark.parametrize(
    "fault",
    [None, "platform", "business", "deny", "disabled", "foreign", "revision", "classification"],
)
def test_analyst_requires_real_platform_and_business_intersection(fault: str | None) -> None:
    business, destination = uuid4(), uuid4()
    request = AnalystEgressRequest(
        business_id=business, destination_id=destination, classifications=("Public",)
    )
    platform = EgressPolicy(
        id=uuid4(),
        revision=1,
        scope="platform",
        environment="TEST",
        destinations=(destination,),
        classifications=("Public",),
    )
    scoped = EgressPolicy(
        id=uuid4(),
        revision=1,
        scope="business",
        business_id=business,
        environment="TEST",
        destinations=(destination,),
        classifications=("Public",),
    )
    values: tuple[EgressPolicy, ...] = (platform, scoped)
    if fault in ("platform", "business"):
        values = tuple(item for item in values if item.scope != fault)
    elif fault == "deny":
        values += (platform.model_copy(update={"id": uuid4(), "effect": "deny"}),)
    elif fault:
        patches: dict[str, dict[str, object]] = {
            "disabled": {"enabled": False},
            "foreign": {"business_id": uuid4()},
            "revision": {"revision": 0},
            "classification": {"classifications": ("Internal",)},
        }
        values = (platform, scoped.model_copy(update=patches[fault]))
    decision = decide_analyst_egress(request, values)
    assert decision.allowed == (fault is None)
    if fault is None:
        assert decision.policy_revisions == ((platform.id, 1), (scoped.id, 1))
