"""AES-GCM ciphertext only in PostgreSQL; the independently managed key is never stored here."""

import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from hmac import compare_digest
from pathlib import Path
from typing import Literal
from uuid import UUID

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from psycopg.types.json import Jsonb
from pydantic import SecretStr

from agent_platform_api.persistence.connection import platform_connection

from .domain import CredentialBinding, CredentialError, ProvisionCredential
from .key_file import MasterKeyFile


def _metadata(binding: CredentialBinding) -> dict[str, str | int]:
    return {
        "format": "model-credential-aes256gcm/1",
        "registry_id": str(binding.registry_id),
        "registry_revision": binding.registry_revision,
        "generation": str(binding.generation),
        "owner_id": str(binding.owner_id),
        "key_id": str(binding.session_id),
        "provider": binding.provider,
        "model_id": binding.model_id,
        "endpoint": binding.endpoint,
        "created_at": binding.created_at.isoformat(),
        "storage": binding.storage,
    }


def _encoded(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


class EncryptedCredentialStore:
    storage: Literal["process_memory", "encrypted_postgres"] = "encrypted_postgres"

    def __init__(
        self,
        dsn: str,
        master_key_file: Path,
        *,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ):
        self.dsn, self.key_file, self.clock = dsn, MasterKeyFile(master_key_file), clock
        self.session_id = self.key_file.read().id
        self._active: dict[UUID, CredentialBinding] = {}

    def __repr__(self) -> str:
        return "EncryptedCredentialStore(encrypted_postgres, secret_material=REDACTED)"

    def expiry(self, now: datetime, retained: datetime | None = None) -> None:
        return None

    def stage(
        self, binding: CredentialBinding, request: ProvisionCredential, actor_id: UUID
    ) -> None:
        try:
            key = self.key_file.read()
            if (
                binding.storage != self.storage
                or binding.session_id != key.id
                or binding.owner_id != actor_id
                or binding.revoked
                or binding.expires_at is not None
            ):
                raise ValueError()
            metadata = _metadata(binding)
            nonce = os.urandom(12)
            plaintext = _encoded(
                {
                    "secret": request.secret.get_secret_value(),
                    "expected_revision": request.expected_revision,
                    "idempotency_key": str(request.idempotency_key),
                }
            )
            ciphertext = AESGCM(key.key).encrypt(nonce, plaintext, _encoded(metadata))
            # Join the caller's transaction: encryption failure/CAS rollback retains the prior Key.
            with platform_connection(self.dsn) as connection:
                connection.execute(
                    "DELETE FROM platform_model_credentials.encrypted_material "
                    "WHERE registry_id=%s AND owner_id=%s",
                    (binding.registry_id, actor_id),
                )
                connection.execute(
                    "INSERT INTO platform_model_credentials.encrypted_material "
                    "(generation,registry_id,owner_id,key_id,nonce,ciphertext,metadata) "
                    "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                    (
                        binding.generation,
                        binding.registry_id,
                        actor_id,
                        key.id,
                        nonce,
                        ciphertext,
                        Jsonb(metadata),
                    ),
                )
        except Exception:
            raise CredentialError("credential_unavailable") from None

    def _read(
        self, generation: UUID, binding: CredentialBinding | None = None
    ) -> tuple[dict[str, object], dict[str, object]] | None:
        try:
            key = self.key_file.read()
            with platform_connection(self.dsn) as connection:
                row = connection.execute(
                    "SELECT key_id,nonce,ciphertext,metadata "
                    "FROM platform_model_credentials.encrypted_material WHERE generation=%s",
                    (generation,),
                ).fetchone()
            if row is None:
                return None
            if row[0] != key.id or binding is not None and row[3] != _metadata(binding):
                raise ValueError()
            raw = AESGCM(key.key).decrypt(bytes(row[1]), bytes(row[2]), _encoded(row[3]))
            value = json.loads(raw)
            if not isinstance(value, dict) or set(value) != {
                "secret",
                "expected_revision",
                "idempotency_key",
            }:
                raise ValueError()
            ProvisionCredential.bounded_secret(SecretStr(value["secret"]))
            return row[3], value
        except Exception:
            raise CredentialError("credential_unavailable") from None

    def replay_matches(
        self, generation: UUID, actor_id: UUID, request: ProvisionCredential
    ) -> bool | None:
        entry = self._read(generation)
        if entry is None:
            return None
        metadata, value = entry
        return (
            metadata["owner_id"] == str(actor_id)
            and value["expected_revision"] == request.expected_revision
            and value["idempotency_key"] == str(request.idempotency_key)
            and compare_digest(str(value["secret"]), request.secret.get_secret_value())
        )

    def activate(self, committed: CredentialBinding) -> None:
        if (
            committed.storage == self.storage
            and committed.session_id == self.session_id
            and not committed.revoked
        ):
            self._active[committed.generation] = committed

    def available(self, binding: CredentialBinding) -> bool:
        if (
            self._active.get(binding.generation) != binding
            or binding.revoked
            or binding.storage != self.storage
        ):
            return False
        try:
            return self._read(binding.generation, binding) is not None
        except CredentialError:
            return False

    def reject_secret_in_text(self, registry_id: UUID, owner_id: UUID, text: str) -> None:
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT generation FROM platform_model_credentials.encrypted_material "
                "WHERE registry_id=%s AND owner_id=%s",
                (registry_id, owner_id),
            ).fetchall()
        for row in rows:
            entry = self._read(row[0])
            if entry and str(entry[1]["secret"]) in text:
                raise CredentialError("credential_invalid_secret")

    def resolve(self, binding: CredentialBinding) -> SecretStr:
        if not self.available(binding):
            raise CredentialError("credential_unavailable")
        entry = self._read(binding.generation, binding)
        if entry is None:
            raise CredentialError("credential_unavailable")
        return SecretStr(str(entry[1]["secret"]))

    def discard(self, generation: UUID) -> None:
        self._active.pop(generation, None)
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "DELETE FROM platform_model_credentials.encrypted_material WHERE generation=%s",
                (generation,),
            )
