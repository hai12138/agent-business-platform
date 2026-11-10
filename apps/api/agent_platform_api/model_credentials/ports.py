from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import datetime
from typing import Literal, Protocol
from uuid import UUID

from pydantic import SecretStr

from agent_platform_api.authorization.domain import Subject
from agent_platform_api.model_governance.domain import MetadataRecord

from .domain import (
    CommandReceipt,
    ConnectionTestRecord,
    CredentialBinding,
    ProvisionCredential,
    SyntheticProbe,
    SyntheticResult,
    TestStatus,
)


class CredentialStore(Protocol):
    session_id: UUID
    storage: Literal["process_memory", "encrypted_postgres"]
    clock: Callable[[], datetime]

    def expiry(self, now: datetime, retained: datetime | None = None) -> datetime | None: ...
    def stage(
        self, binding: CredentialBinding, request: ProvisionCredential, actor_id: UUID
    ) -> None: ...
    def replay_matches(
        self, generation: UUID, actor_id: UUID, request: ProvisionCredential
    ) -> bool | None: ...
    def activate(self, committed: CredentialBinding) -> None: ...
    def available(self, binding: CredentialBinding) -> bool: ...
    def reject_secret_in_text(self, registry_id: UUID, text: str) -> None: ...
    def resolve(self, binding: CredentialBinding) -> SecretStr: ...
    def discard(self, generation: UUID) -> None: ...


class CredentialAuthority(Protocol):
    def require(
        self,
        subject: Subject,
        resource: Literal["model_registry", "model_credential"],
        action: str,
        registry_id: UUID,
        owner_id: UUID | None,
        trace: UUID,
        *,
        initial_provision: bool = False,
    ) -> None:
        """Check current enabled Human, explicit TEST grants and custodian storage facts."""
        ...


class CredentialRepository(Protocol):
    def transaction(self) -> AbstractContextManager[None]:
        """Use platform transaction/security latch; may join an outer HTTP transaction."""
        ...

    def registry(self, registry_id: UUID) -> MetadataRecord: ...

    def credential(self, registry_id: UUID) -> CredentialBinding | None: ...

    def committed_binding(self, generation: UUID) -> CredentialBinding | None:
        """Read with an independent connection, never uncommitted ambient transaction state."""
        ...

    def command(self, actor_id: UUID, idempotency_key: UUID) -> CommandReceipt | None: ...

    def provision(
        self,
        binding: CredentialBinding,
        expected_revision: int,
        reason: str,
        trace: UUID,
        requested_by: UUID,
    ) -> MetadataRecord:
        """Atomic registry CAS/reference revision, binding and identity-only Outbox."""
        ...

    def revoke(
        self,
        binding: CredentialBinding,
        expected_revision: int,
        reason: str,
        trace: UUID,
        requested_by: UUID,
    ) -> MetadataRecord:
        """Atomic registry CAS/revision, revoked binding and identity-only Outbox."""
        ...

    def save_command(self, receipt: CommandReceipt) -> None:
        """Unique actor/key; persist only these non-secret fields with command mutation."""
        ...

    def test(self, test_id: UUID) -> ConnectionTestRecord | None: ...

    def save_test(
        self,
        record: ConnectionTestRecord,
        expected_status: TestStatus | None,
    ) -> bool:
        """Insert (None) or compare-and-set status, atomically with identity-only event."""
        ...


class SyntheticConnectionTransport(Protocol):
    @property
    def evidence_kind(self) -> Literal["synthetic_transport"]: ...

    def run(self, probe: SyntheticProbe, secret: SecretStr) -> SyntheticResult:
        """Injected in tests only; no actual network or provider implementation is accepted."""
        ...
