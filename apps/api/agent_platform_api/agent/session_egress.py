"""Field egress for query results sent to the agent model: the analyst decision, per field.

Each value is mapped to its field in the frozen business version. The decision is
`decide_analyst_egress` for the agent model's destination, the field's classification, the
platform policies and the Business policies (CR-SESSION-EGRESS-INHERIT-20261223): a Public or
Internal field without a Business rule inherits the platform rule, an existing Business rule still
has to allow and a deny always applies; Sensitive and Restricted need an explicit Business allow;
untouched auto-created Business rules are not rules. A field whose `egress_policy` references a
Business rule is decided by exactly that rule (plus denies). Allowed values stay; everything else
becomes "已屏蔽" and is listed in `withheld`, and a field missing from the blueprint is withheld.
"""

from collections.abc import Callable
from typing import Any
from uuid import UUID

from pydantic import JsonValue

from agent_platform_api.business.domain import DataField, ResourceReference
from agent_platform_api.capability.egress import (
    AnalystEgressRequest,
    EgressPolicy,
    decide_analyst_egress,
    is_auto_business_policy,
)

from .agent_session import SessionTool
from .errors import AgentError

WITHHELD = "已屏蔽"


class QueryResultEgress:
    def __init__(
        self,
        fields: Callable[[UUID, UUID], tuple[DataField, ...]],
        policies: Callable[[], tuple[EgressPolicy, ...]],
        destination: Callable[[ResourceReference], UUID | None],
    ) -> None:
        self.fields, self.policies, self.destination = fields, policies, destination

    def __call__(self, data: JsonValue, tool: SessionTool, policy: ResourceReference) -> JsonValue:
        destination = self.destination(policy)
        if destination is None:
            raise AgentError("session_result_egress_destination_unavailable")
        reference = tool.capability.reference
        known = {
            str(field.id): field
            for field in self.fields(reference.business_id, reference.business_version_id)
        }
        current = tuple(
            item
            for item in self.policies()
            if item.environment == "TEST"
            and (
                item.scope == "platform"
                or (item.scope == "business" and item.business_id == reference.business_id)
            )
        )
        withheld: list[str] = []
        cache: dict[str, bool] = {}

        def allowed(field_id: str) -> bool:
            if field_id not in cache:
                field = known.get(field_id)
                cache[field_id] = field is not None and self._decide(
                    field, current, reference.business_id, destination
                )
            return cache[field_id]

        def walk(node: Any) -> Any:
            if isinstance(node, list):
                return [walk(item) for item in node]
            if not isinstance(node, dict):
                return node
            if {"id", "value", "label"} <= set(node):
                if allowed(str(node["id"])):
                    return node
                withheld.append(str(node.get("label", node["id"])))
                return {**node, "value": WITHHELD}
            return {key: walk(value) for key, value in node.items()}

        result: JsonValue = walk(data)
        if isinstance(result, dict):
            names: list[JsonValue] = list(sorted(set(withheld)))
            return {**result, "withheld": names}
        return result

    def allows(self, field: DataField, business: UUID, policy: ResourceReference) -> bool:
        """The egress decision for one field of one business, as applied to query results."""
        destination = self.destination(policy)
        if destination is None:
            raise AgentError("session_result_egress_destination_unavailable")
        current = tuple(
            item
            for item in self.policies()
            if item.environment == "TEST"
            and (
                item.scope == "platform"
                or (item.scope == "business" and item.business_id == business)
            )
        )
        return self._decide(field, current, business, destination)

    @staticmethod
    def _decide(
        field: DataField, current: tuple[EgressPolicy, ...], business: UUID, destination: UUID
    ) -> bool:
        reference = field.egress_policy
        platform = tuple(item for item in current if item.scope == "platform")
        business_policies = tuple(item for item in current if item.scope == "business")
        referenced = (
            next((item for item in current if item.id == reference.resource_id), None)
            if reference is not None
            else None
        )
        # A platform rule is mandatory already and followed by id: its reference version is
        # authoring evidence, the decision below always uses the current revision.
        inherit = False
        if reference is not None and not (
            referenced is not None and referenced.scope == "platform"
        ):
            business_policies = tuple(
                item
                for item in business_policies
                if item.effect == "deny"
                or (
                    item.id == reference.resource_id
                    and (not reference.version.isdigit() or item.revision == int(reference.version))
                )
            )
        else:
            business_policies = tuple(
                item for item in business_policies if not is_auto_business_policy(item)
            )
            inherit = field.classification in ("Public", "Internal")
        decision = decide_analyst_egress(
            AnalystEgressRequest(
                business_id=business,
                destination_id=destination,
                classifications=(field.classification,),
            ),
            platform + business_policies,
            business_optional=inherit,
        )
        return decision.allowed
