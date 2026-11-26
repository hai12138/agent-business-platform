from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import ValidationError

from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.model_selection import agent_policy_reference, resolve_agent_model
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.model_governance.direct_model import DirectModelPolicies
from agent_platform_api.model_governance.domain import (
    MetadataError,
    MetadataRecord,
    ModelConfiguration,
    PolicyConfiguration,
)

MODEL = ResourceReference(resource_id=uuid4(), version="1")
POLICY = ResourceReference(resource_id=uuid4(), version="3")


def configuration(**extra: Any) -> AgentConfiguration:
    return AgentConfiguration(name="agent", **extra)


def test_a_configuration_without_model_serializes_exactly_as_before() -> None:
    legacy = configuration(model_policy=POLICY)
    assert "model" not in legacy.model_dump(mode="json")
    assert AgentConfiguration.model_validate(legacy.model_dump(mode="json")) == legacy
    chosen = configuration(model=MODEL, model_policy=POLICY)
    assert chosen.model_dump(mode="json")["model"]["resource_id"] == str(MODEL.resource_id)
    with pytest.raises(ValidationError):
        configuration(model=ResourceReference(resource_id=uuid4(), version="latest"))


def test_resolver_prefers_the_model_and_uses_a_legacy_policy_only_as_a_selector() -> None:
    assert resolve_agent_model(configuration(model=MODEL, model_policy=POLICY)) == MODEL
    assert resolve_agent_model(configuration(model_policy=POLICY)) == POLICY
    assert resolve_agent_model(configuration()) is None
    assert agent_policy_reference(configuration(model=MODEL, model_policy=POLICY)) == POLICY


class Repository:
    def __init__(self, model: ModelConfiguration, *, disabled: bool = False) -> None:
        self.model_id = MODEL.resource_id
        self.model, self.disabled = model, disabled
        self.records: dict[UUID, MetadataRecord] = {}

    def get(self, kind: str, identity: UUID, revision: int | None = None) -> MetadataRecord:
        if kind == "registry":
            return self._record(identity, self.model, self.disabled)
        return self.records[identity]

    def ids(self, kind: str, limit: int, offset: int) -> tuple[UUID, ...]:
        return tuple(self.records)[offset : offset + limit]

    def save(
        self, kind: str, config: PolicyConfiguration, actor: UUID, trace: UUID, reason: str
    ) -> MetadataRecord:
        record = self._record(uuid4(), config, False)
        self.records[record.id] = record
        return record

    @staticmethod
    def _record(identity: UUID, config: Any, disabled: bool) -> MetadataRecord:
        now = datetime.now(UTC)
        return MetadataRecord(
            id=identity,
            revision=1,
            selected_revision=1,
            configuration=config,
            disabled=disabled,
            actor_id=uuid4(),
            trace_id=uuid4(),
            reason="r",
            created_at=now,
            updated_at=now,
        )


def chat_model(location: str = "cloud") -> ModelConfiguration:
    return ModelConfiguration(
        name="m",
        provider="p",
        model_id="x",
        endpoint="https://example.invalid/v1",
        type="Chat",
        location=location,
        environment="TEST",  # type: ignore[arg-type]
    )


def test_direct_policies_are_limit_free_idempotent_and_named_as_hidden() -> None:
    repository = Repository(chat_model())
    direct = DirectModelPolicies(repository)  # type: ignore[arg-type]
    agent, actor = uuid4(), uuid4()
    first = direct.ensure(MODEL, agent, actor)
    assert direct.ensure(MODEL, agent, actor) == first
    assert len(repository.records) == 2  # shared platform parent + one agent policy
    for record in repository.records.values():
        config = record.configuration
        assert isinstance(config, PolicyConfiguration)
        assert config.name.startswith("direct-model:")
        assert config.bindings == ({"fast": MODEL} if config.scope == "agent" else {})
        assert all(value is None for value in config.limits.model_dump().values())
    other = direct.ensure(MODEL, uuid4(), actor)
    assert other != first and len(repository.records) == 3


def test_a_disabled_or_non_chat_model_cannot_be_chosen() -> None:
    with pytest.raises(MetadataError):
        DirectModelPolicies(Repository(chat_model(), disabled=True)).ensure(  # type: ignore[arg-type]
            MODEL, uuid4(), uuid4()
        )
    embedding = chat_model().model_copy(update={"type": "Embedding"})
    with pytest.raises(MetadataError):
        DirectModelPolicies(Repository(embedding)).ensure(MODEL, uuid4(), uuid4())  # type: ignore[arg-type]
