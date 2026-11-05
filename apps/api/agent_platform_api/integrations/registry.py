from datetime import UTC, datetime
from uuid import UUID, uuid4

from agent_platform_api.capability.errors import CapabilityConflict, CapabilityNotFound

from .domain import BindingConfiguration, DataSource, IntegrationEvent, SourceKind, binding_adapter
from .repository import IntegrationRepository


class IntegrationRegistry:
    """Trusted source registry commands. The public facade supplies current authority."""

    def __init__(self, repository: IntegrationRepository) -> None:
        self.repository = repository

    def create_source(
        self,
        *,
        name: str,
        kind: SourceKind,
        actor_id: UUID,
        trace_id: UUID,
        identifier: UUID | None = None,
    ) -> DataSource:
        now = datetime.now(UTC)
        source = DataSource(
            id=identifier or uuid4(),
            name=name,
            kind=kind,
            revision=1,
            created_at=now,
            updated_at=now,
        )
        event = IntegrationEvent(
            id=uuid4(),
            source_id=source.id,
            operation="source.created",
            revision=1,
            actor_id=actor_id,
            trace_id=trace_id,
            occurred_at=now,
        )
        if identifier is None:
            return self.repository.save_source(source, event, None)

        def existing() -> DataSource:
            saved = self.repository.source(identifier)
            if (saved.name, saved.kind) != (name, kind) or not any(
                e.operation == "source.created" and e.actor_id == actor_id
                for e in self.repository.events(identifier)
            ):
                raise CapabilityConflict("source_creation_request_conflict")
            return saved

        try:
            return existing()
        except CapabilityNotFound:
            pass
        try:
            return self.repository.save_source(source, event, None)
        except CapabilityConflict:
            return existing()

    def source(self, source_id: UUID) -> DataSource:
        return self.repository.source(source_id)

    def sources(self) -> tuple[DataSource, ...]:
        return self.repository.sources()

    def bindings(self, source_id: UUID) -> tuple[BindingConfiguration, ...]:
        self.source(source_id)
        return self.repository.bindings(source_id)

    def events(self, source_id: UUID) -> tuple[IntegrationEvent, ...]:
        self.source(source_id)
        return self.repository.events(source_id)

    def disable_source(
        self, source_id: UUID, expected: int, *, actor_id: UUID, trace_id: UUID
    ) -> DataSource:
        with self.repository.transaction():
            before = self.source(source_id)
            if before.revision != expected:
                raise CapabilityConflict("revision_conflict")
            now = datetime.now(UTC)
            source = before.model_copy(
                update={"revision": expected + 1, "enabled": False, "updated_at": now}
            )
            event = IntegrationEvent(
                id=uuid4(),
                source_id=source.id,
                operation="source.disabled",
                revision=source.revision,
                actor_id=actor_id,
                trace_id=trace_id,
                occurred_at=now,
            )
            return self.repository.save_source(source, event, expected)

    def bind(
        self, config: BindingConfiguration, *, actor_id: UUID, trace_id: UUID
    ) -> BindingConfiguration:
        config = binding_adapter.validate_python(config.model_dump(mode="json"))
        with self.repository.transaction():
            source = self.source(config.source_id)
            if not source.enabled:
                raise CapabilityConflict("source_disabled")
            if source.kind != config.kind:
                raise CapabilityConflict("source_kind_mismatch")
            event = IntegrationEvent(
                id=uuid4(),
                source_id=source.id,
                binding_id=config.id,
                operation="binding.created",
                revision=config.revision,
                actor_id=actor_id,
                trace_id=trace_id,
                occurred_at=datetime.now(UTC),
            )
            return self.repository.store_binding(config, event)

    def resolve(self, binding_id: UUID, revision: int, environment: str) -> BindingConfiguration:
        with self.repository.transaction():
            config = self.repository.binding(binding_id, revision)
            if not self.source(config.source_id).enabled:
                raise CapabilityConflict("source_disabled")
            current = max(
                (
                    item
                    for item in self.repository.bindings(config.source_id)
                    if item.id == binding_id
                ),
                key=lambda item: item.revision,
            )
            if not current.enabled:
                raise CapabilityConflict("binding_disabled")
            if not config.enabled or config.environment != environment:
                raise CapabilityConflict("binding_mismatch")
            return config
