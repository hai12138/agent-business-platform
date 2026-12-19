import hashlib
import json
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Literal, Protocol
from uuid import UUID, uuid4

from pydantic import Field

from agent_platform_api.integrations.registry import IntegrationRegistry

from .contracts import ProviderReference
from .domain import CapabilityKind
from .errors import CapabilityConflict
from .models import ContractModel
from .service import CapabilityRegistry


class DiscoveredColumn(ContractModel):
    name: str = Field(min_length=1, max_length=63)
    data_type: str = Field(min_length=1, max_length=100)
    nullable: bool


class DatabaseMetadata(ContractModel):
    binding: ProviderReference
    schema_name: str
    table_name: str
    columns: tuple[DiscoveredColumn, ...] = Field(min_length=1, max_length=100)


class MetadataPort(Protocol):
    def discover_database(
        self, binding: ProviderReference, environment: str
    ) -> DatabaseMetadata: ...


class DetectedCandidate(ContractModel):
    capability_id: UUID
    name: str
    kind: CapabilityKind
    locator: str


class DiscoveryRun(ContractModel):
    id: UUID
    source_id: UUID
    kind: Literal["openapi", "postgresql"]
    digest: str
    actor_id: UUID
    trace_id: UUID
    occurred_at: datetime
    candidates: tuple[DetectedCandidate, ...]
    metadata: DatabaseMetadata | None = None


class DiscoveryRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]: ...
    def find(self, source_id: UUID, digest: str) -> DiscoveryRun | None: ...
    def save(self, run: DiscoveryRun) -> DiscoveryRun: ...
    def history(self, source_id: UUID) -> tuple[DiscoveryRun, ...]: ...


class CapabilityDiscovery:
    def __init__(
        self,
        integrations: IntegrationRegistry,
        registry: CapabilityRegistry,
        repository: DiscoveryRepository,
        metadata: MetadataPort | None = None,
    ) -> None:
        self.integrations, self.registry, self.repository = integrations, registry, repository
        self.metadata = metadata

    def history(self, source_id: UUID) -> tuple[DiscoveryRun, ...]:
        self.integrations.source(source_id)
        return self.repository.history(source_id)

    def discover_openapi(
        self,
        source_id: UUID,
        document: dict[str, object],
        *,
        actor_id: UUID,
        trace_id: UUID,
    ) -> DiscoveryRun:
        # Never persist uploaded documents/examples/credentials or resolve remote references.
        try:
            encoded = json.dumps(document, sort_keys=True, allow_nan=False).encode()
            if len(encoded) > 2_000_000 or not str(document.get("openapi", "")).startswith("3."):
                raise ValueError()
            paths = document.get("paths")
            if not isinstance(paths, dict) or not paths or len(paths) > 500:
                raise ValueError()
            descriptors: list[tuple[str, CapabilityKind, str]] = []
            for path, methods in sorted(paths.items()):
                if not isinstance(path, str) or not path.startswith("/") or len(path) > 1000:
                    raise ValueError()
                if not isinstance(methods, dict) or "$ref" in methods:
                    raise ValueError()
                for method, operation in sorted(methods.items()):
                    if method not in ("get", "post", "put", "patch", "delete"):
                        continue
                    if not isinstance(operation, dict) or "$ref" in operation:
                        raise ValueError()
                    name = operation.get("operationId", method.upper() + " " + path)
                    if not isinstance(name, str) or not name or len(name) > 160 or "\x00" in name:
                        raise ValueError()
                    descriptors.append(
                        (
                            name,
                            CapabilityKind.QUERY if method == "get" else CapabilityKind.ACTION,
                            method.upper() + " " + path,
                        )
                    )
            if not descriptors or len(descriptors) > 500:
                raise ValueError()
        except (ValueError, TypeError, RecursionError):
            raise CapabilityConflict("unsupported_api_document") from None
        digest = hashlib.sha256(b"openapi:" + encoded).hexdigest()
        return self._record(source_id, "openapi", digest, descriptors, actor_id, trace_id)

    def discover_database(
        self,
        binding: ProviderReference,
        *,
        actor_id: UUID,
        trace_id: UUID,
    ) -> DiscoveryRun:
        if self.metadata is None:
            raise CapabilityConflict("metadata_provider_unavailable")
        observed = self.metadata.discover_database(binding, "TEST")
        if observed.binding != binding:
            raise CapabilityConflict("metadata_binding_mismatch")
        return self.observe_database(observed, actor_id=actor_id, trace_id=trace_id)

    def observe_database(
        self, observed: DatabaseMetadata, *, actor_id: UUID, trace_id: UUID
    ) -> DiscoveryRun:
        """Trusted metadata observation; never an HTTP-supplied publication assertion."""
        observed = DatabaseMetadata.model_validate(observed.model_dump(mode="json"))
        binding = observed.binding
        digest = hashlib.sha256(b"postgresql:" + observed.model_dump_json().encode()).hexdigest()
        locator = observed.schema_name + "." + observed.table_name
        return self._record(
            binding.source_id,
            "postgresql",
            digest,
            [("Query " + locator, CapabilityKind.QUERY, locator)],
            actor_id,
            trace_id,
            observed,
        )

    def _record(
        self,
        source_id: UUID,
        kind: Literal["openapi", "postgresql"],
        digest: str,
        descriptors: list[tuple[str, CapabilityKind, str]],
        actor_id: UUID,
        trace_id: UUID,
        metadata: DatabaseMetadata | None = None,
    ) -> DiscoveryRun:
        with self.repository.transaction():
            source = self.integrations.source(source_id)
            if not source.enabled:
                raise CapabilityConflict("source_disabled")
            if source.kind not in (("rest",) if kind == "openapi" else ("postgresql", "mysql")):
                raise CapabilityConflict("source_kind_mismatch")
            previous = self.repository.find(source_id, digest)
            if previous is not None:
                return previous
            candidates = []
            for name, capability_kind, locator in descriptors:
                detected = self.registry.detect(
                    name=name,
                    kind=capability_kind,
                    source_id=source_id,
                    actor_id=actor_id,
                    trace_id=trace_id,
                )
                candidates.append(
                    DetectedCandidate(
                        capability_id=detected.id,
                        name=name,
                        kind=capability_kind,
                        locator=locator,
                    )
                )
            return self.repository.save(
                DiscoveryRun(
                    id=uuid4(),
                    source_id=source_id,
                    kind=kind,
                    digest=digest,
                    actor_id=actor_id,
                    trace_id=trace_id,
                    occurred_at=datetime.now(UTC),
                    candidates=tuple(candidates),
                    metadata=metadata,
                )
            )
