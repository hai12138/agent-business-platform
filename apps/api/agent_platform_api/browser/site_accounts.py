# ruff: noqa: E501
"""Encrypted personal site accounts (platform_browser.site_credential).

Username and password are one AES-256-GCM ciphertext; the associated data binds the row id, the
owner, the site and the key id, so a copied row does not decrypt elsewhere. Listings never
contain the username or password; only the login tool reveals them, to fill a page."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import psycopg
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from . import site_key
from .site_match import normalise_site

MAX_ACCOUNTS = 50


class SiteAccountError(Exception):
    def __init__(self, code: str, status: int = 422) -> None:
        super().__init__(code)
        self.code, self.status = code, status


@dataclass(frozen=True, repr=False)
class RevealedAccount:
    id: UUID
    label: str
    site: str
    username: str
    password: str

    def __repr__(self) -> str:
        return f"RevealedAccount(label={self.label!r}, site={self.site!r}, secrets=REDACTED)"


def _aad(identity: UUID, owner: UUID, site: str, key_id: UUID) -> bytes:
    return json.dumps(
        {
            "format": "site-credential-aes256gcm/1",
            "id": str(identity),
            "owner": str(owner),
            "site": site,
            "key": str(key_id),
        },
        sort_keys=True,
        separators=(",", ":"),
    ).encode()


class SiteAccountStore:
    def __init__(self, dsn: str, key_path: Path) -> None:
        self._dsn, self._key_path = dsn, key_path

    def _key(self) -> site_key.SiteKey:
        try:
            return site_key.read(self._key_path)
        except site_key.SiteKeyError:
            raise SiteAccountError("site_credential_key_unavailable", 503) from None

    def _seal(
        self, identity: UUID, owner: UUID, site: str, username: str, password: str
    ) -> tuple[UUID, bytes, bytes]:
        key = self._key()
        nonce = os.urandom(12)
        body = json.dumps({"u": username, "p": password}, ensure_ascii=False).encode()
        return (
            key.id,
            nonce,
            AESGCM(key.key).encrypt(nonce, body, _aad(identity, owner, site, key.id)),
        )

    @staticmethod
    def _checked(
        label: str, site: str, username: str | None, password: str | None, creating: bool
    ) -> str:
        if not 1 <= len(label.strip()) <= 80:
            raise SiteAccountError("site_account_label_invalid")
        domain = normalise_site(site)
        if domain is None:
            raise SiteAccountError("site_account_site_invalid")
        if creating and (not username or not password):
            raise SiteAccountError("site_account_credentials_required")
        for value in (username, password):
            if value is not None and not 1 <= len(value) <= 500:
                raise SiteAccountError("site_account_credentials_invalid")
        return domain

    def list(self, owner: UUID) -> list[dict[str, Any]]:
        with psycopg.connect(self._dsn) as c:
            rows = c.execute(
                "SELECT id, label, site, updated_at FROM platform_browser.site_credential"
                " WHERE owner_id = %s AND deleted_at IS NULL ORDER BY label, id",
                (owner,),
            ).fetchall()
        return [
            {"id": str(r[0]), "label": r[1], "site": r[2], "updated_at": r[3].isoformat()}
            for r in rows
        ]

    def create(
        self, owner: UUID, label: str, site: str, username: str, password: str
    ) -> dict[str, Any]:
        domain = self._checked(label, site, username, password, True)
        identity = uuid4()
        key_id, nonce, ciphertext = self._seal(identity, owner, domain, username, password)
        with psycopg.connect(self._dsn) as c:
            count = c.execute(
                "SELECT count(*) FROM platform_browser.site_credential WHERE owner_id = %s AND deleted_at IS NULL",
                (owner,),
            ).fetchone()
            if count and count[0] >= MAX_ACCOUNTS:
                raise SiteAccountError("site_account_limit", 409)
            c.execute(
                "INSERT INTO platform_browser.site_credential (id, owner_id, label, site, key_id, nonce, ciphertext)"
                " VALUES (%s,%s,%s,%s,%s,%s,%s)",
                (identity, owner, label.strip(), domain, key_id, nonce, ciphertext),
            )
        return {"id": str(identity), "label": label.strip(), "site": domain}

    def update(
        self,
        owner: UUID,
        identity: UUID,
        label: str | None,
        site: str | None,
        username: str | None,
        password: str | None,
    ) -> dict[str, Any]:
        """Label, site and either secret are optional; secrets are only ever replaced."""
        current = self._row(owner, identity)
        if current is None:
            raise SiteAccountError("site_account_not_found", 404)
        new_label = (label if label is not None else current["label"]).strip()
        new_site = self._checked(
            new_label, site if site is not None else current["site"], username, password, False
        )
        existing = self._open(current, owner)
        new_user = username if username is not None else existing["u"]
        new_pass = password if password is not None else existing["p"]
        key_id, nonce, ciphertext = self._seal(identity, owner, new_site, new_user, new_pass)
        with psycopg.connect(self._dsn) as c:
            c.execute(
                "UPDATE platform_browser.site_credential SET label=%s, site=%s, key_id=%s, nonce=%s,"
                " ciphertext=%s, updated_at=now() WHERE id=%s AND owner_id=%s AND deleted_at IS NULL",
                (new_label, new_site, key_id, nonce, ciphertext, identity, owner),
            )
        return {"id": str(identity), "label": new_label, "site": new_site}

    def delete(self, owner: UUID, identity: UUID) -> None:
        with psycopg.connect(self._dsn) as c:
            done = c.execute(
                "UPDATE platform_browser.site_credential SET deleted_at=now(), nonce=''::bytea, ciphertext=''::bytea"
                " WHERE id=%s AND owner_id=%s AND deleted_at IS NULL",
                (identity, owner),
            ).rowcount
        if not done:
            raise SiteAccountError("site_account_not_found", 404)

    def _row(self, owner: UUID, identity: UUID) -> dict[str, Any] | None:
        with psycopg.connect(self._dsn) as c:
            row = c.execute(
                "SELECT id, label, site, key_id, nonce, ciphertext FROM platform_browser.site_credential"
                " WHERE id=%s AND owner_id=%s AND deleted_at IS NULL",
                (identity, owner),
            ).fetchone()
        if row is None:
            return None
        return {
            "id": row[0],
            "label": row[1],
            "site": row[2],
            "key_id": row[3],
            "nonce": bytes(row[4]),
            "ciphertext": bytes(row[5]),
        }

    def _open(self, row: dict[str, Any], owner: UUID) -> dict[str, str]:
        key = self._key()
        if key.id != row["key_id"]:
            raise SiteAccountError("site_credential_key_unavailable", 503)
        try:
            plain = AESGCM(key.key).decrypt(
                row["nonce"], row["ciphertext"], _aad(row["id"], owner, row["site"], key.id)
            )
            opened: dict[str, str] = json.loads(plain)
            return opened
        except Exception:
            raise SiteAccountError("site_account_unreadable", 500) from None

    def reveal(self, owner: UUID, identity: UUID) -> RevealedAccount:
        """For the login tool only: the decrypted account of its own owner."""
        row = self._row(owner, identity)
        if row is None:
            raise SiteAccountError("site_account_not_found", 404)
        secret = self._open(row, owner)
        return RevealedAccount(row["id"], row["label"], row["site"], secret["u"], secret["p"])
