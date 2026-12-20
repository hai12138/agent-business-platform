"""Data source credentials entered in the page: AES-GCM under the source master key.

Write-only on create and replace; reads return masked values; `reveal` returns the plaintext to a
caller the application has authorised and records an event every time. `resolve` serves the
runtime (database password, bearer token, API key, basic login) before the operator environment."""

from __future__ import annotations

import json
from typing import Any, Literal
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from pydantic import Field

from agent_platform_api.capability.errors import (
    CapabilityConflict,
    CapabilityNotFound,
    CapabilityUnavailable,
)
from agent_platform_api.capability.models import ContractModel
from agent_platform_api.persistence.connection import platform_connection

from .credentials import CredentialMaterial, CredentialPort, CredentialUnavailable
from .source_key import SourceKey, SourceKeyError

StoredKind = Literal["database_password", "bearer", "api_key", "basic"]
MASK = "********"
SECRET_FIELDS: dict[str, tuple[str, ...]] = {
    "database_password": ("password",),
    "bearer": ("token",),
    "api_key": ("value",),
    "basic": ("username", "password"),
}
OPTIONAL_FIELDS = {"api_key": ("name", "in")}


class SecretInput(ContractModel):
    """The plaintext fields of one credential; the set a kind needs is checked on write."""

    password: str | None = Field(default=None, repr=False, max_length=2048)
    token: str | None = Field(default=None, repr=False, max_length=4096)
    value: str | None = Field(default=None, repr=False, max_length=4096)
    username: str | None = Field(default=None, repr=False, max_length=256)
    name: str | None = Field(default=None, max_length=64, pattern=r"^[A-Za-z0-9_\-]+$")
    location: Literal["header", "query"] | None = Field(default=None, alias="in")


class CredentialView(ContractModel):
    id: UUID
    name: str
    kind: StoredKind
    source_id: UUID | None
    revision: int
    masked: dict[str, str]
    created_at: str
    updated_at: str


class RevealedCredential(ContractModel):
    id: UUID
    kind: StoredKind
    revision: int
    secret: dict[str, str]


def _payload(kind: str, secret: SecretInput) -> dict[str, str]:
    data = secret.model_dump(by_alias=True, exclude_none=True)
    needed = SECRET_FIELDS[kind]
    if any(not data.get(field) for field in needed):
        raise CapabilityConflict("credential_secret_incomplete")
    allowed = {*needed, *OPTIONAL_FIELDS.get(kind, ())}
    payload = {k: str(v) for k, v in data.items() if k in allowed}
    if any("\x00" in v or "\r" in v or "\n" in v for v in payload.values()):
        raise CapabilityConflict("credential_secret_invalid")
    if kind == "basic" and ":" in payload["username"]:
        raise CapabilityConflict("credential_secret_invalid")
    if kind == "api_key" and bool(payload.get("name")) != bool(payload.get("in")):
        raise CapabilityConflict("credential_secret_invalid")
    return payload


def _masked(kind: str, payload: dict[str, str]) -> dict[str, str]:
    shown = {k: MASK for k in SECRET_FIELDS[kind] if k != "username"}
    if kind == "basic":
        shown["username"] = payload["username"]
    if kind == "api_key" and payload.get("name"):
        shown["name"], shown["in"] = payload["name"], payload["in"]
    return shown


def _aad(credential_id: UUID, kind: str, revision: int) -> bytes:
    return f"source-credential/1:{credential_id}:{kind}:{revision}".encode()


class SourceCredentialStore:
    def __init__(self, dsn: str, key: SourceKey | None) -> None:
        self._dsn, self._key = dsn, key

    @property
    def enabled(self) -> bool:
        return self._key is not None

    def _require_key(self) -> SourceKey:
        if self._key is None:
            raise CapabilityUnavailable("source_credential_key_unavailable")
        return self._key

    def _encrypt(
        self, credential_id: UUID, kind: str, revision: int, payload: dict[str, str]
    ) -> tuple[bytes, bytes]:
        import os

        nonce = os.urandom(12)
        sealed = AESGCM(self._require_key().key).encrypt(
            nonce, json.dumps(payload).encode(), _aad(credential_id, kind, revision)
        )
        return nonce, sealed

    def _decrypt(self, row: Any) -> dict[str, str]:
        key = self._require_key()
        if row["key_id"] != key.id:
            raise CredentialUnavailable()
        try:
            plain = AESGCM(key.key).decrypt(
                bytes(row["nonce"]),
                bytes(row["ciphertext"]),
                _aad(row["id"], row["kind"], row["revision"]),
            )
            value = json.loads(plain)
        except (InvalidTag, ValueError):
            raise CredentialUnavailable() from None
        if not isinstance(value, dict):
            raise CredentialUnavailable()
        return {str(k): str(v) for k, v in value.items()}

    def _view(self, row: Any, payload: dict[str, str] | None = None) -> CredentialView:
        hint = row["public_hint"]
        return CredentialView(
            id=row["id"],
            name=row["name"],
            kind=row["kind"],
            source_id=row["source_id"],
            revision=row["revision"],
            masked={str(k): str(v) for k, v in hint.items()},
            created_at=row["created_at"].isoformat(),
            updated_at=row["updated_at"].isoformat(),
        )

    def create(
        self, *, name: str, kind: StoredKind, secret: SecretInput, source_id: UUID | None,
        actor_id: UUID, trace_id: UUID,
    ) -> CredentialView:  # fmt: skip
        payload = _payload(kind, secret)
        credential_id = uuid4()
        nonce, sealed = self._encrypt(credential_id, kind, 1, payload)
        with platform_connection(self._dsn, row_factory=_dict_row()) as c:
            row = c.execute(
                "INSERT INTO platform_integration.credentials (id, name, kind, source_id, key_id,"
                " nonce, ciphertext, public_hint, created_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)"
                " RETURNING *",
                (credential_id, name, kind, source_id, self._require_key().id, nonce, sealed,
                 _jsonb(_masked(kind, payload)), actor_id),
            ).fetchone()  # fmt: skip
            self._event(c, credential_id, source_id, "created", 1, actor_id, trace_id)
        assert row is not None
        return self._view(row)

    def replace(
        self, credential_id: UUID, *, secret: SecretInput, name: str | None, actor_id: UUID,
        trace_id: UUID,
    ) -> CredentialView:  # fmt: skip
        with platform_connection(self._dsn, row_factory=_dict_row()) as c:
            current = c.execute(
                "SELECT * FROM platform_integration.credentials WHERE id = %s FOR UPDATE",
                (credential_id,),
            ).fetchone()
            if current is None:
                raise CapabilityNotFound("credential_not_found")
            payload = _payload(current["kind"], secret)
            revision = current["revision"] + 1
            nonce, sealed = self._encrypt(credential_id, current["kind"], revision, payload)
            row = c.execute(
                "UPDATE platform_integration.credentials SET revision = %s, key_id = %s,"
                " nonce = %s, ciphertext = %s, public_hint = %s, name = COALESCE(%s, name),"
                " updated_at = now() WHERE id = %s RETURNING *",
                (revision, self._require_key().id, nonce, sealed,
                 _jsonb(_masked(current["kind"], payload)), name, credential_id),
            ).fetchone()  # fmt: skip
            self._event(
                c, credential_id, current["source_id"], "replaced", revision, actor_id, trace_id
            )
        assert row is not None
        return self._view(row)

    def get(self, credential_id: UUID) -> CredentialView:
        with platform_connection(self._dsn, row_factory=_dict_row()) as c:
            row = c.execute(
                "SELECT * FROM platform_integration.credentials WHERE id = %s", (credential_id,)
            ).fetchone()
        if row is None:
            raise CapabilityNotFound("credential_not_found")
        return self._view(row)

    def source_of(self, credential_id: UUID) -> UUID | None:
        return self.get(credential_id).source_id

    def by_kind(self, kind: StoredKind | None = None) -> tuple[CredentialView, ...]:
        with platform_connection(self._dsn, row_factory=_dict_row()) as c:
            rows = c.execute(
                "SELECT * FROM platform_integration.credentials"
                " WHERE (%s::text IS NULL OR kind = %s) ORDER BY created_at, id",
                (kind, kind),
            ).fetchall()
        return tuple(self._view(row) for row in rows if row.get("disabled_at") is None)

    def disable(self, credential_id: UUID, *, actor_id: UUID, trace_id: UUID) -> CredentialView:
        """No longer resolved, listed or revealed; the material stays sealed, the event is kept."""
        with platform_connection(self._dsn, row_factory=_dict_row()) as c:
            row = c.execute(
                "UPDATE platform_integration.credentials SET updated_at = now(),"
                " disabled_at = COALESCE(disabled_at, now()) WHERE id = %s RETURNING *",
                (credential_id,),
            ).fetchone()
            if row is None:
                raise CapabilityNotFound("credential_not_found")
            self._event(
                c, credential_id, row["source_id"], "disabled", row["revision"], actor_id, trace_id
            )
        return self._view(row)

    def reveal(self, credential_id: UUID, *, actor_id: UUID, trace_id: UUID) -> RevealedCredential:
        """Plaintext for an authorised caller; the event is written in the same transaction, so a
        reveal without its record cannot happen."""
        with platform_connection(self._dsn, row_factory=_dict_row()) as c:
            row = c.execute(
                "SELECT * FROM platform_integration.credentials WHERE id = %s", (credential_id,)
            ).fetchone()
            if row is None:
                raise CapabilityNotFound("credential_not_found")
            if row.get("disabled_at") is not None:
                raise CapabilityConflict("credential_disabled")
            try:
                payload = self._decrypt(row)
            except CredentialUnavailable:
                raise CapabilityConflict("credential_unreadable") from None
            self._event(
                c, credential_id, row["source_id"], "revealed", row["revision"], actor_id, trace_id
            )
        return RevealedCredential(
            id=credential_id, kind=row["kind"], revision=row["revision"], secret=payload
        )

    def events(self, credential_id: UUID) -> list[dict[str, Any]]:
        with platform_connection(self._dsn, row_factory=_dict_row()) as c:
            return list(
                c.execute(
                    "SELECT action, revision, actor_id, trace_id FROM"
                    " platform_integration.credential_events WHERE credential_id = %s"
                    " ORDER BY sequence",
                    (credential_id,),
                ).fetchall()
            )

    @staticmethod
    def _event(
        c: Any, credential_id: UUID, source_id: UUID | None, action: str, revision: int,
        actor_id: UUID, trace_id: UUID,
    ) -> None:  # fmt: skip
        c.execute(
            "INSERT INTO platform_integration.credential_events"
            " (credential_id, source_id, action, revision, actor_id, trace_id)"
            " VALUES (%s,%s,%s,%s,%s,%s)",
            (credential_id, source_id, action, revision, actor_id, trace_id),
        )

    # -- runtime -----------------------------------------------------------------------------
    def resolve(self, credential_id: UUID, environment: str) -> CredentialMaterial:
        if self._key is None:
            raise CredentialUnavailable()
        with platform_connection(self._dsn, row_factory=_dict_row()) as c:
            present = c.execute(
                "SELECT to_regclass('platform_integration.credentials') IS NOT NULL AS present"
            ).fetchone()
            if present is None or not present["present"]:
                raise CredentialUnavailable()
            row = c.execute(
                "SELECT * FROM platform_integration.credentials WHERE id = %s", (credential_id,)
            ).fetchone()
        if row is None or row.get("disabled_at") is not None:
            raise CredentialUnavailable()
        payload = self._decrypt(row)
        kind = row["kind"]
        if kind == "database_password":
            return CredentialMaterial(database_password=payload["password"])
        if kind == "bearer":
            return CredentialMaterial(bearer_token=payload["token"])
        if kind == "api_key":
            return CredentialMaterial(
                api_key=payload["value"],
                api_key_name=payload.get("name"),
                api_key_in=payload.get("in"),
            )
        return CredentialMaterial(
            basic_username=payload["username"], basic_password=payload["password"]
        )

    def available(self, credential_id: UUID) -> bool:
        try:
            self.resolve(credential_id, "TEST")
            return True
        except (CredentialUnavailable, SourceKeyError):
            return False


class CompositeCredentialResolver:
    """The page-entered store first, then the operator environment."""

    def __init__(self, store: SourceCredentialStore, fallback: CredentialPort) -> None:
        self.store, self.fallback = store, fallback

    def resolve(self, credential_id: UUID, environment: str) -> CredentialMaterial:
        if self.store.enabled:
            try:
                return self.store.resolve(credential_id, environment)
            except CredentialUnavailable:
                pass
        return self.fallback.resolve(credential_id, environment)


def _dict_row() -> Any:
    from psycopg.rows import dict_row

    return dict_row


def _jsonb(value: dict[str, str]) -> Any:
    from psycopg.types.json import Jsonb

    return Jsonb(value)
