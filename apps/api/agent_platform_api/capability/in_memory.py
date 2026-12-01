from threading import RLock
from uuid import UUID

from .domain import Capability, CapabilityEvent
from .errors import CapabilityConflict, CapabilityNotFound


class InMemoryCapabilityRepository:
    def __init__(self) -> None:
        self._values: dict[tuple[UUID, int], Capability] = {}
        self._events: list[CapabilityEvent] = []
        self._lock = RLock()

    def save(
        self, capability: Capability, event: CapabilityEvent, expected_revision: int | None
    ) -> Capability:
        with self._lock:
            key = capability.id, capability.version
            previous = self._values.get(key)
            if (previous.revision if previous else None) != expected_revision:
                raise CapabilityConflict("revision_conflict")
            self._values[key] = capability.model_copy(deep=True)
            self._events.append(event)
            return capability.model_copy(deep=True)

    def get(self, capability_id: UUID, version: int = 1) -> Capability:
        with self._lock:
            value = self._values.get((capability_id, version))
            if value is None:
                raise CapabilityNotFound("capability_not_found")
            return value.model_copy(deep=True)

    def list(self) -> tuple[Capability, ...]:
        with self._lock:
            return tuple(value.model_copy(deep=True) for value in self._values.values())

    def versions(self, capability_id: UUID) -> tuple[Capability, ...]:
        with self._lock:
            return tuple(
                value.model_copy(deep=True)
                for (identity, _), value in sorted(self._values.items(), key=lambda i: i[0][1])
                if identity == capability_id
            )

    def events(self, capability_id: UUID) -> tuple[CapabilityEvent, ...]:
        with self._lock:
            return tuple(e for e in self._events if e.capability_id == capability_id)
