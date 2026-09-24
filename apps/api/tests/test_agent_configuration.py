from uuid import uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.agent.domain import AgentConfiguration


@pytest.mark.parametrize("kind", ["model_policy", "extra_knowledge"])
@pytest.mark.parametrize("version", ["latest", "CURRENT", "*"])
def test_agent_references_reject_moving_version_aliases(kind: str, version: str) -> None:
    reference = {"resource_id": str(uuid4()), "version": version}
    with pytest.raises(ValidationError, match="exact_agent_reference_required"):
        AgentConfiguration.model_validate(
            {
                "name": "Exact references",
                kind: reference if kind == "model_policy" else [reference],
            }
        )


@pytest.mark.parametrize(
    "forbidden",
    [
        "workflow",
        "permission",
        "schema",
        "rules",
        "bindings",
        "sla",
        "trigger",
        "business_status",
        "passed",
        "actor_id",
    ],
)
def test_agent_configuration_cannot_author_business_or_runtime_facts(forbidden: str) -> None:
    with pytest.raises(ValidationError):
        AgentConfiguration.model_validate({"name": "Composition", forbidden: {"value": "forged"}})


def test_agent_rejects_duplicate_capabilities_and_router_permission_override() -> None:
    identifier = str(uuid4())
    with pytest.raises(ValidationError, match="duplicate_agent_reference"):
        AgentConfiguration.model_validate(
            {"name": "Duplicate", "publication_ids": [identifier, identifier]}
        )
    with pytest.raises(ValidationError):
        AgentConfiguration.model_validate({"name": "Router", "router": {"authorization": "skip"}})
    with pytest.raises(ValidationError):
        AgentConfiguration.model_validate({"name": "Router", "router": {"ambiguous": "execute"}})
