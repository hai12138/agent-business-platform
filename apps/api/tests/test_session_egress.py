"""Field egress for query results sent to the agent model (unit tests with real policy objects)."""

from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.session_egress import WITHHELD, QueryResultEgress
from agent_platform_api.capability.egress import EgressPolicy

BUSINESS, VERSION, DESTINATION = uuid4(), uuid4(), uuid4()
POLICY = SimpleNamespace(resource_id=uuid4(), version="1")


def field(classification: str, egress: Any = None) -> Any:
    return SimpleNamespace(id=uuid4(), classification=classification, egress_policy=egress)


def policy(scope: str, classifications: tuple[str, ...], **changes: Any) -> EgressPolicy:
    values: dict[str, Any] = {
        "id": uuid4(),
        "revision": 1,
        "scope": scope,
        "environment": "TEST",
        "destinations": (DESTINATION,),
        "classifications": classifications,
    }
    if scope == "business":
        values["business_id"] = BUSINESS
    return EgressPolicy.model_validate(values | changes)


def tool() -> Any:
    reference = SimpleNamespace(business_id=BUSINESS, business_version_id=VERSION)
    return SimpleNamespace(capability=SimpleNamespace(reference=reference))


def result(fields: list[Any]) -> dict[str, Any]:
    return {
        "summary": {"business_status_label": "进行中"},
        "fields": [
            {"id": str(f.id), "label": f"字段{i}", "value": f"值{i}"} for i, f in enumerate(fields)
        ],
    }


def egress(
    fields: list[Any], policies: list[EgressPolicy], destination: UUID | None = DESTINATION
) -> QueryResultEgress:
    return QueryResultEgress(
        lambda _b, _v: tuple(fields), lambda: tuple(policies), lambda _p: destination
    )


ALL = ("Public", "Internal", "Sensitive", "Restricted")


def test_allow_all_to_the_destination_keeps_every_classification() -> None:
    fields = [field(c) for c in ("Public", "Internal", "Sensitive")]
    out = egress(fields, [policy("platform", ALL), policy("business", ALL)])(
        result(fields), tool(), POLICY
    )
    assert [f["value"] for f in out["fields"]] == ["值0", "值1", "值2"] and out["withheld"] == []  # type: ignore[index,call-overload]


def test_platform_public_only_withholds_internal_and_sensitive_values() -> None:
    fields = [field("Public"), field("Internal"), field("Sensitive")]
    out: Any = egress(fields, [policy("platform", ("Public",)), policy("business", ALL)])(
        result(fields), tool(), POLICY
    )
    assert [f["value"] for f in out["fields"]] == ["值0", WITHHELD, WITHHELD]
    assert (
        out["withheld"] == ["字段1", "字段2"]
        and out["summary"]["business_status_label"] == "进行中"
    )


def test_field_policy_reference_narrows_and_unmapped_fields_are_withheld() -> None:
    sensitive_policy = policy("business", ("Sensitive",))
    referenced = field("Sensitive", SimpleNamespace(resource_id=sensitive_policy.id, version="1"))
    other = field("Sensitive", SimpleNamespace(resource_id=uuid4(), version="1"))
    out: Any = egress([referenced, other], [policy("platform", ALL), sensitive_policy])(
        result([referenced, other]), tool(), POLICY
    )
    assert [f["value"] for f in out["fields"]] == ["值0", WITHHELD]
    unmapped = result([field("Public")])
    assert (
        egress([], [policy("platform", ALL), policy("business", ALL)])(unmapped, tool(), POLICY)[
            "fields"
        ][0]["value"]
        == WITHHELD
    )  # type: ignore[index,call-overload]
    denied: Any = egress(
        [referenced],
        [
            policy("platform", ALL),
            sensitive_policy,
            policy("business", ("Sensitive",), effect="deny"),
        ],
    )(result([referenced]), tool(), POLICY)
    assert denied["fields"][0]["value"] == WITHHELD


def test_without_a_destination_or_mandatory_policies_nothing_is_sent() -> None:
    fields = [field("Public")]
    with pytest.raises(AgentError):
        egress(fields, [policy("platform", ALL)], destination=None)(result(fields), tool(), POLICY)
    out: Any = egress(fields, [policy("platform", ALL)])(result(fields), tool(), POLICY)
    assert out["fields"][0]["value"] == WITHHELD
    other_destination: Any = egress(
        fields, [policy("platform", ALL), policy("business", ALL)], destination=uuid4()
    )(result(fields), tool(), POLICY)
    assert other_destination["fields"][0]["value"] == WITHHELD


def test_a_reference_to_a_platform_policy_follows_it_by_id_with_the_current_decision() -> None:
    platform_policy = policy("platform", ALL, revision=10)
    current = field("Sensitive", SimpleNamespace(resource_id=platform_policy.id, version="10"))
    stale = field("Sensitive", SimpleNamespace(resource_id=platform_policy.id, version="9"))
    out: Any = egress([current, stale], [platform_policy, policy("business", ALL)])(
        result([current, stale]), tool(), POLICY
    )
    assert [f["value"] for f in out["fields"]] == ["值0", "值1"]
    narrow: Any = egress([current], [platform_policy, policy("business", ("Public",))])(
        result([current]), tool(), POLICY
    )
    assert narrow["fields"][0]["value"] == WITHHELD
