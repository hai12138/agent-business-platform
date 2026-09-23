from uuid import uuid4

from agent_platform_api.capability.egress import EgressPolicy, EgressRequest, EgressService


def test_egress_requires_all_scopes_and_tightening_wins_over_access() -> None:
    business, destination, deployment_id = uuid4(), uuid4(), uuid4()
    request = EgressRequest(
        business_id=business,
        environment="TEST",
        destination_id=destination,
        classifications=("Internal",),
        deployment_id=deployment_id,
    )
    platform = EgressPolicy(
        id=uuid4(),
        revision=1,
        scope="platform",
        environment="TEST",
        destinations=(destination,),
        classifications=("Public", "Internal"),
    )
    business_policy = EgressPolicy(
        id=uuid4(),
        revision=1,
        scope="business",
        business_id=business,
        environment="TEST",
        destinations=(destination,),
        classifications=("Internal",),
    )
    deployment = EgressPolicy(
        id=uuid4(),
        revision=1,
        scope="deployment",
        business_id=business,
        deployment_id=deployment_id,
        environment="TEST",
        destinations=(destination,),
        classifications=("Internal",),
    )
    service = EgressService()
    policies = (platform, business_policy, deployment)
    assert service.decide(request, policies).allowed
    assert not service.decide(request, ()).allowed
    assert not service.decide(request, (platform, business_policy)).allowed
    tightened = deployment.model_copy(update={"revision": 2, "classifications": ("Public",)})
    assert not service.decide(request, (platform, business_policy, tightened)).allowed
    denied = business_policy.model_copy(update={"id": uuid4(), "effect": "deny"})
    assert not service.decide(request, (*policies, denied)).allowed
    for changed in (
        request.model_copy(update={"environment": "PROD"}),
        request.model_copy(update={"destination_id": uuid4()}),
        request.model_copy(update={"classifications": ("Restricted",)}),
        request.model_copy(update={"business_id": uuid4()}),
    ):
        assert not service.decide(changed, policies).allowed
