from typing import Protocol
from uuid import UUID

from .domain import Capability, CapabilityEvent


class CapabilityRepository(Protocol):
    def save(
        self, capability: Capability, event: CapabilityEvent, expected_revision: int | None
    ) -> Capability: ...

    def get(self, capability_id: UUID, version: int = 1) -> Capability: ...

    def list(self) -> tuple[Capability, ...]: ...

    def versions(self, capability_id: UUID) -> tuple[Capability, ...]: ...

    def events(self, capability_id: UUID) -> tuple[CapabilityEvent, ...]: ...
