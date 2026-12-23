"""Field egress for query results sent to the agent model (unit tests with real policy objects)."""

from types import SimpleNamespace
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid4, uuid5

import pytest

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.session_egress import WITHHELD, QueryResultEgress
from agent_platform_api.capability.egress import EgressPolicy

BUSINESS, VERSION, DESTINATION = uuid4(), uuid4(), uuid4()
POLICY: Any = SimpleNamespace(resource_id=uuid4(), version="1")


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
    assert out["fields"][0]["value"] == "值0"  # no Business rule: inherits the platform rule
    bare: Any = egress(fields, [policy("business", ALL)])(result(fields), tool(), POLICY)
    assert bare["fields"][0]["value"] == WITHHELD  # the platform rule stays mandatory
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


def test_summary_values_pass_the_same_field_egress_as_the_fields_themselves() -> None:
    public, sensitive = field("Public"), field("Sensitive")
    data: Any = result([public, sensitive])
    data["summary"]["summary_items"] = [
        {"id": str(public.id), "label": "事项", "value": "采购笔记本"},
        {"id": str(sensitive.id), "label": "身份证", "value": "110101199001011234"},
    ]
    out: Any = egress(
        [public, sensitive], [policy("platform", ("Public",)), policy("business", ALL)]
    )(data, tool(), POLICY)
    assert [i["value"] for i in out["summary"]["summary_items"]] == ["采购笔记本", WITHHELD]
    assert "110101199001011234" not in str(out) and "身份证" in out["withheld"]


def test_a_capability_result_carries_only_the_summary_values_it_declares() -> None:
    from agent_platform_api.agent.capability_queries import _declared_summary
    from agent_platform_api.runtime.query_models import RuntimeSummary
    from agent_platform_api.runtime.tasks import SummaryItem

    declared, other = uuid4(), uuid4()
    summary = RuntimeSummary.model_construct(
        summary_items=(
            SummaryItem(id=declared, label="事项", value="a"),
            SummaryItem(id=other, label="金额", value="1"),
        )
    )
    candidate: Any = SimpleNamespace(declaration=SimpleNamespace(output_fields=(declared,)))
    assert [i.id for i in _declared_summary(summary, candidate).summary_items or ()] == [declared]
    nothing: Any = SimpleNamespace(declaration=SimpleNamespace(output_fields=()))
    assert _declared_summary(summary, nothing).summary_items is None


def auto_rule(destination: UUID = DESTINATION) -> EgressPolicy:
    """The per-destination Public rule older versions created by themselves, still untouched."""
    identity = uuid5(NAMESPACE_URL, f"s6-dsh-core:{destination}:{BUSINESS}")
    return policy("business", ("Public",), id=identity, destinations=(destination,))


def values(fields: list[Any], policies: list[EgressPolicy]) -> list[str]:
    out: Any = egress(fields, policies)(result(fields), tool(), POLICY)
    return [item["value"] for item in out["fields"]]


PLATFORM = ("Public", "Internal")


def test_internal_fields_inherit_the_platform_rule_and_a_real_business_rule_still_tightens() -> (
    None
):
    fields = [field("Internal"), field("Public")]
    shown, hidden = ["值0", "值1"], [WITHHELD, "值1"]
    platform = policy("platform", PLATFORM)
    assert values(fields, [platform, auto_rule()]) == shown  # the production shape
    assert values(fields, [platform]) == shown
    edited = auto_rule().model_copy(update={"revision": 2})  # the user's own rule now
    assert values(fields, [platform, edited]) == hidden
    deny = policy("business", ("Internal",), effect="deny")
    assert values(fields, [platform, deny]) == hidden
    assert values(fields, [platform, auto_rule(), deny]) == hidden
    assert values(fields, [policy("platform", ("Public",)), auto_rule()]) == hidden
    elsewhere = policy("platform", PLATFORM, destinations=(uuid4(),))
    assert values(fields, [elsewhere]) == [WITHHELD, WITHHELD]


@pytest.mark.parametrize("classification", ["Sensitive", "Restricted"])
def test_sensitive_and_restricted_need_an_explicit_business_allow(classification: str) -> None:
    fields = [field(classification)]
    platform = policy("platform", ALL)
    assert values(fields, [platform]) == [WITHHELD]
    assert values(fields, [platform, auto_rule()]) == [WITHHELD]
    assert values(fields, [platform, policy("business", PLATFORM)]) == [WITHHELD]
    allow = policy("business", ALL)
    assert values(fields, [platform, allow]) == ["值0"]
    assert values(fields, [platform, allow, auto_rule()]) == ["值0"]  # an auto rule is no rule


@pytest.mark.parametrize("classification", ["Internal", "Sensitive"])
def test_an_unresolved_business_reference_stays_withheld(classification: str) -> None:
    gone = SimpleNamespace(resource_id=uuid4(), version="1")
    fields = [field(classification, gone)]
    platform = policy("platform", ALL)
    assert values(fields, [platform]) == [WITHHELD]
    assert values(fields, [platform, auto_rule()]) == [WITHHELD]
    assert values(fields, [platform, policy("business", ALL)]) == [WITHHELD]
    stale = policy("business", ALL, revision=3)
    mismatched = [field(classification, SimpleNamespace(resource_id=stale.id, version="2"))]
    assert values(mismatched, [platform, stale]) == [WITHHELD]


def test_a_platform_reference_inherits_like_no_reference_for_public_and_internal() -> None:
    platform = policy("platform", ALL)
    reference = SimpleNamespace(resource_id=platform.id, version="1")
    fields = [field("Internal", reference), field("Sensitive", reference)]
    assert values(fields, [platform, auto_rule()]) == ["值0", WITHHELD]


def test_inherited_summary_items_and_the_single_field_decision_follow() -> None:
    internal, sensitive = field("Internal"), field("Sensitive")
    rules = [policy("platform", ALL), auto_rule()]
    data: Any = result([internal, sensitive])
    data["summary"]["summary_items"] = [
        {"id": str(internal.id), "label": "事项", "value": "采购笔记本"},
        {"id": str(sensitive.id), "label": "身份证", "value": "110101199001011234"},
    ]
    governed = egress([internal, sensitive], rules)
    out: Any = governed(data, tool(), POLICY)
    assert [i["value"] for i in out["summary"]["summary_items"]] == ["采购笔记本", WITHHELD]
    assert governed.allows(internal, BUSINESS, POLICY)
    assert not governed.allows(sensitive, BUSINESS, POLICY)
