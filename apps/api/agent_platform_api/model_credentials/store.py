"""Bounded TEST process memory. No disk, environment, IPC or secret logging."""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from hmac import compare_digest, digest
from secrets import token_bytes
from threading import RLock
from typing import Literal
from uuid import UUID, uuid4

from pydantic import SecretStr

from .domain import CredentialBinding, CredentialError, ProvisionCredential


@dataclass(slots=True, repr=False)
class _Entry:
    binding: CredentialBinding
    secret: SecretStr = field(repr=False)
    actor_id: UUID
    idempotency_key: UUID
    fingerprint: bytes = field(repr=False)
    active: bool = False


class MemoryCredentialStore:
    """One API/worker process; TTL limits use, not maximum memory retention.

    Expired entries are pruned on subsequent store operations, not by a background
    timer. Managed memory is not cryptographic zeroization; an idle process may retain
    expired bytes until another operation or process exit.
    """

    storage: Literal["process_memory", "encrypted_postgres"] = "process_memory"

    def expiry(self, now: datetime, retained: datetime | None = None) -> datetime:
        return min(now + self.ttl, retained) if retained else now + self.ttl

    def __init__(
        self,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        ttl: timedelta = timedelta(minutes=30),
        capacity: int = 10,
    ) -> None:
        if (
            not timedelta(0) < ttl <= timedelta(minutes=30)
            or type(capacity) is not int
            or not 1 <= capacity <= 10
            or clock().tzinfo is None
        ):
            raise CredentialError("credential_store_configuration")
        self.session_id = uuid4()
        self.ttl, self.capacity, self.clock = ttl, capacity, clock
        self._entries: dict[UUID, _Entry] = {}
        self._fingerprint_key = token_bytes(32)
        self._lock = RLock()

    def __repr__(self) -> str:
        return "MemoryCredentialStore(process_memory, secret_material=REDACTED)"

    def _prune(self) -> None:
        now = self.clock()
        for generation, entry in tuple(self._entries.items()):
            if entry.binding.expires_at is None or entry.binding.expires_at <= now:
                del self._entries[generation]

    def _fingerprint(self, request: ProvisionCredential) -> bytes:
        # Only ephemeral; neither this digest nor the raw material crosses the repository port.
        content = (
            request.model_dump_json(exclude={"reason"}).encode()
            + b"\0"
            + request.secret.get_secret_value().encode()
        )
        return digest(self._fingerprint_key, content, sha256)

    def stage(
        self,
        binding: CredentialBinding,
        request: ProvisionCredential,
        actor_id: UUID,
    ) -> None:
        with self._lock:
            self._prune()
            if (
                binding.session_id != self.session_id
                or binding.storage != self.storage
                or binding.owner_id != actor_id
                or binding.revoked
                or binding.expires_at is None
                or binding.expires_at <= self.clock()
                or binding.expires_at <= binding.created_at
                or binding.expires_at - binding.created_at > self.ttl
                or binding.generation in self._entries
            ):
                raise CredentialError("credential_unavailable")
            if len(self._entries) >= self.capacity:
                raise CredentialError("credential_capacity_exceeded")
            self._entries[binding.generation] = _Entry(
                binding,
                request.secret,
                actor_id,
                request.idempotency_key,
                self._fingerprint(request),
            )

    def replay_matches(
        self,
        generation: UUID,
        actor_id: UUID,
        request: ProvisionCredential,
    ) -> bool | None:
        with self._lock:
            self._prune()
            entry = self._entries.get(generation)
            if entry is None:
                return None
            return (
                entry.actor_id == actor_id
                and entry.idempotency_key == request.idempotency_key
                and compare_digest(entry.fingerprint, self._fingerprint(request))
            )

    def activate(self, committed: CredentialBinding) -> None:
        """Caller must supply an independently read, already committed exact binding."""
        with self._lock:
            self._prune()
            entry = self._entries.get(committed.generation)
            if entry is None or entry.binding != committed or committed.revoked:
                return
            entry.active = True
            for generation, other in tuple(self._entries.items()):
                if (
                    other.binding.registry_id == committed.registry_id
                    and generation != committed.generation
                ):
                    del self._entries[generation]

    def available(self, binding: CredentialBinding) -> bool:
        with self._lock:
            self._prune()
            entry = self._entries.get(binding.generation)
            return bool(entry and entry.active and entry.binding == binding and not binding.revoked)

    def reject_secret_in_text(self, registry_id: UUID, owner_id: UUID, text: str) -> None:
        """Prevent accidental copying of owned active/staged material into durable reasons."""
        with self._lock:
            self._prune()
            for entry in self._entries.values():
                if (
                    entry.binding.registry_id == registry_id
                    and entry.actor_id == owner_id
                    and entry.secret.get_secret_value() in text
                ):
                    raise CredentialError("credential_invalid_secret")

    def resolve(self, binding: CredentialBinding) -> SecretStr:
        """Internal only, after durable claim and current exact authority/admission checks."""
        with self._lock:
            if not self.available(binding):
                raise CredentialError("credential_unavailable")
            return self._entries[binding.generation].secret

    def discard(self, generation: UUID) -> None:
        with self._lock:
            self._entries.pop(generation, None)
