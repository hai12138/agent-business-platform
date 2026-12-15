from typing import Literal, Self
from uuid import NAMESPACE_URL, UUID, uuid5

from pydantic import Field, ValidationError, model_validator

from agent_platform_api.environment import Environment

from .models import ContractModel

Classification = Literal["Public", "Internal", "Sensitive", "Restricted"]


class EgressRequest(ContractModel):
    business_id: UUID
    deployment_id: UUID
    destination_id: UUID
    environment: Environment = "TEST"
    classifications: tuple[Classification, ...] = Field(min_length=1, max_length=200)


class TestEgressRequest(ContractModel):
    destination_id: UUID
    environment: Literal["TEST"] = "TEST"
    classifications: tuple[Classification, ...] = Field(min_length=1, max_length=200)


class EgressPolicy(ContractModel):
    id: UUID
    revision: int = Field(ge=1)
    scope: Literal["platform", "business", "deployment"]
    business_id: UUID | None = None
    deployment_id: UUID | None = None
    environment: Environment
    destinations: tuple[UUID, ...] = Field(min_length=1, max_length=1000)
    classifications: tuple[Classification, ...] = Field(min_length=1, max_length=4)
    effect: Literal["allow", "deny"] = "allow"
    enabled: bool = True

    @model_validator(mode="after")
    def exact_boundary(self) -> Self:
        if (self.scope != "platform") != (self.business_id is not None):
            raise ValueError("explicit Business boundary required")
        if (self.scope == "deployment") != (self.deployment_id is not None):
            raise ValueError("explicit deployment boundary required")
        return self


class EgressDecision(ContractModel):
    allowed: bool
    code: str
    policy_revisions: tuple[tuple[UUID, int], ...] = ()


class EgressService:
    """Pure tightening-only decision over authoritative current policy inputs, not HTTP claims."""

    def decide_test(
        self, request: TestEgressRequest, policies: tuple[EgressPolicy, ...]
    ) -> EgressDecision:
        """Catalog fixtures have no Business/deployment; platform policy is mandatory."""
        try:
            request = TestEgressRequest.model_validate(request.model_dump(mode="json"))
            policies = tuple(
                EgressPolicy.model_validate(item.model_dump(mode="json")) for item in policies
            )
        except ValidationError:
            return EgressDecision(allowed=False, code="invalid_egress_facts")
        if len({item.id for item in policies}) != len(policies):
            return EgressDecision(allowed=False, code="ambiguous_egress_policy")
        applicable = tuple(
            item for item in policies if item.scope == "platform" and item.environment == "TEST"
        )
        evidence = tuple((item.id, item.revision) for item in applicable)
        if not any(item.effect == "allow" for item in applicable):
            return EgressDecision(
                allowed=False, code="missing_mandatory_policy", policy_revisions=evidence
            )
        for item in applicable:
            destination = request.destination_id in item.destinations
            if not item.enabled:
                return EgressDecision(
                    allowed=False, code="policy_disabled", policy_revisions=evidence
                )
            if item.effect == "deny":
                if destination and set(request.classifications).intersection(item.classifications):
                    return EgressDecision(
                        allowed=False, code="explicit_deny", policy_revisions=evidence
                    )
            elif not destination or not set(request.classifications) <= set(item.classifications):
                return EgressDecision(
                    allowed=False, code="egress_restricted", policy_revisions=evidence
                )
        return EgressDecision(allowed=True, code="allowed", policy_revisions=evidence)

    def decide(self, request: EgressRequest, policies: tuple[EgressPolicy, ...]) -> EgressDecision:
        try:
            request = EgressRequest.model_validate(request.model_dump(mode="json"))
            policies = tuple(
                EgressPolicy.model_validate(p.model_dump(mode="json")) for p in policies
            )
        except ValidationError:
            return EgressDecision(allowed=False, code="invalid_egress_facts")
        if len({p.id for p in policies}) != len(policies):
            return EgressDecision(allowed=False, code="ambiguous_egress_policy")
        applicable = tuple(
            p
            for p in policies
            if p.environment == request.environment
            and (p.business_id is None or p.business_id == request.business_id)
            and (p.deployment_id is None or p.deployment_id == request.deployment_id)
        )
        evidence = tuple((p.id, p.revision) for p in applicable)
        if {p.scope for p in applicable if p.effect == "allow"} != {
            "platform",
            "business",
            "deployment",
        }:
            return EgressDecision(
                allowed=False, code="missing_mandatory_policy", policy_revisions=evidence
            )
        for policy in applicable:
            destination_matches = request.destination_id in policy.destinations
            classifications = set(request.classifications)
            if not policy.enabled:
                return EgressDecision(
                    allowed=False, code="policy_disabled", policy_revisions=evidence
                )
            if policy.effect == "deny":
                if destination_matches and classifications.intersection(policy.classifications):
                    return EgressDecision(
                        allowed=False, code="explicit_deny", policy_revisions=evidence
                    )
            elif not destination_matches or not classifications <= set(policy.classifications):
                return EgressDecision(
                    allowed=False, code="egress_restricted", policy_revisions=evidence
                )
        return EgressDecision(allowed=True, code="allowed", policy_revisions=evidence)


class AnalystEgressRequest(ContractModel):
    business_id: UUID
    destination_id: UUID
    environment: Literal["TEST"] = "TEST"
    classifications: tuple[Classification, ...] = Field(min_length=1, max_length=200)


def is_auto_business_policy(policy: EgressPolicy) -> bool:
    """The per-destination Business rule that older versions created by themselves when a model was
    first used for a Business, and only while it is still exactly that: a later edit makes it the
    user's own rule. Identified by its derived id and its untouched content."""
    if (
        policy.scope != "business"
        or policy.business_id is None
        or policy.deployment_id is not None
        or len(policy.destinations) != 1
    ):
        return False
    destination = policy.destinations[0]
    return (
        policy.id == uuid5(NAMESPACE_URL, f"s6-dsh-core:{destination}:{policy.business_id}")
        and policy.revision == 1
        and policy.environment == "TEST"
        and policy.effect == "allow"
        and policy.enabled
        and policy.classifications == ("Public",)
    )


def decide_analyst_egress(
    request: AnalystEgressRequest,
    policies: tuple[EgressPolicy, ...],
    *,
    business_optional: bool = False,
) -> EgressDecision:
    """A modeling conversation has a Business, no Deployment; both actual scopes tighten.

    With `business_optional`, a missing Business rule means "inherit the platform rule": the
    platform allow stays mandatory, a Business rule that exists still has to allow (and a deny
    still wins). Untouched auto-created Business rules are not rules (`is_auto_business_policy`)."""
    try:
        request = AnalystEgressRequest.model_validate(request.model_dump())
        policies = tuple(EgressPolicy.model_validate(p.model_dump()) for p in policies)
    except ValidationError:
        return EgressDecision(allowed=False, code="invalid_egress_facts")
    if len({p.id for p in policies}) != len(policies):
        return EgressDecision(allowed=False, code="ambiguous_egress_policy")
    if business_optional:
        policies = tuple(p for p in policies if not is_auto_business_policy(p))
    applicable = tuple(
        p
        for p in policies
        if p.environment == "TEST"
        and (
            p.scope == "platform" or p.scope == "business" and p.business_id == request.business_id
        )
    )
    evidence = tuple((p.id, p.revision) for p in applicable)
    allowing = {p.scope for p in applicable if p.effect == "allow"}
    if "platform" not in allowing if business_optional else allowing != {"platform", "business"}:
        return EgressDecision(
            allowed=False, code="missing_mandatory_policy", policy_revisions=evidence
        )
    for policy in applicable:
        matches = request.destination_id in policy.destinations
        classifications = set(request.classifications)
        if not policy.enabled:
            return EgressDecision(allowed=False, code="policy_disabled", policy_revisions=evidence)
        if policy.effect == "deny":
            if matches and classifications.intersection(policy.classifications):
                return EgressDecision(
                    allowed=False, code="explicit_deny", policy_revisions=evidence
                )
        elif not matches or not classifications <= set(policy.classifications):
            return EgressDecision(
                allowed=False, code="egress_restricted", policy_revisions=evidence
            )
    return EgressDecision(allowed=True, code="allowed", policy_revisions=evidence)
