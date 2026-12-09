"""Dedicated confidential-client Keycloak Admin REST adapter for platform accounts.

Stdlib urllib only: default TLS context, no proxy, redirects rejected, bounded
bodies and fixed safe errors. Tokens, secrets, response bodies and provider text
never appear in exceptions, logs or reprs.
"""

from __future__ import annotations

import json
import math
import re
import ssl
from dataclasses import dataclass
from time import monotonic
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import (
    HTTPHandler,
    HTTPRedirectHandler,
    HTTPSHandler,
    ProxyHandler,
    Request,
    build_opener,
)

from pydantic import SecretStr

from agent_platform_api.authentication.keycloak import validate_keycloak_issuer

from .errors import (
    AccountConflictError,
    AccountNotFoundError,
    IdentityAdminUnavailableError,
)

_MAX_BODY = 256 * 1024
_TOKEN_LIFETIME_SLACK = 30.0


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(
        self, req: Request, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        return None


class _StatusError(Exception):
    def __init__(self, status: int) -> None:
        super().__init__("identity_admin_status")
        self.status = status


@dataclass(frozen=True, slots=True)
class KeycloakUser:
    id: str
    username: str
    enabled: bool
    attributes: dict[str, tuple[str, ...]]
    service_account_client_id: str | None


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError
        result[key] = value
    return result


def _person_name_parts(name: str) -> tuple[str, str]:
    """Split a platform display name into Keycloak first/last name parts."""
    tokens = name.strip().split()
    if len(tokens) > 1:
        return " ".join(tokens[:-1]), tokens[-1]
    compact = "".join(tokens)
    if len(compact) >= 2:
        return compact[1:], compact[0]
    return compact, compact


def _user(row: Any) -> KeycloakUser | None:
    if not isinstance(row, dict):
        raise IdentityAdminUnavailableError("identity_admin_response")
    subject = row.get("id")
    username = row.get("username")
    service_account = row.get("serviceAccountClientId")
    if (
        not isinstance(subject, str)
        or not 1 <= len(subject) <= 1024
        or not isinstance(username, str)
        or not 1 <= len(username) <= 256
        or row.get("enabled") not in (True, False)
        or (service_account is not None and not isinstance(service_account, str))
    ):
        raise IdentityAdminUnavailableError("identity_admin_response")
    raw_attributes = row.get("attributes", {})
    if not isinstance(raw_attributes, dict):
        raise IdentityAdminUnavailableError("identity_admin_response")
    attributes: dict[str, tuple[str, ...]] = {}
    for key, values in raw_attributes.items():
        if (
            not isinstance(key, str)
            or not isinstance(values, list)
            or any(not isinstance(value, str) for value in values)
        ):
            raise IdentityAdminUnavailableError("identity_admin_response")
        attributes[key] = tuple(values)
    return KeycloakUser(
        id=subject,
        username=username,
        enabled=row["enabled"] is True,
        attributes=attributes,
        service_account_client_id=service_account,
    )


class KeycloakUserAdmin:
    """Client-credentials Admin REST client bound to one trusted realm."""

    def __init__(
        self,
        issuer: str,
        client_id: str,
        client_secret: str,
        *,
        opener: Any = None,
        timeout: float = 10.0,
        internal_base_url: str | None = None,
    ) -> None:
        try:
            validate_keycloak_issuer(issuer)
            target = urlsplit(issuer)
            realm = re.fullmatch(r"((?:/[A-Za-z0-9._~-]+)*)/realms/([A-Za-z0-9._~-]+)", target.path)
            if (
                realm is None
                or any(part in {".", ".."} for part in target.path.split("/"))
                or target.hostname is None
                or not isinstance(client_id, str)
                or re.fullmatch(r"[A-Za-z0-9._:-]{1,256}", client_id) is None
                or not isinstance(client_secret, str)
                or not 1 <= len(client_secret) <= 4096
                or not math.isfinite(timeout)
                or not 0 < timeout <= 30
            ):
                raise ValueError
            self._origin = f"{target.scheme}://{target.hostname}"
            if target.port is not None:
                self._origin += f":{target.port}"
            self._prefix = realm[1]
            self._token_path = target.path + "/protocol/openid-connect/token"
            plain_http = False
            if internal_base_url is not None:
                # Calls go to the internal URL (realm path rebuilt from the public issuer).
                internal = urlsplit(internal_base_url)
                if internal.scheme not in ("http", "https") or internal.hostname is None:
                    raise ValueError
                plain_http = internal.scheme == "http"
                self._origin = f"{internal.scheme}://{internal.hostname}"
                if internal.port is not None:
                    self._origin += f":{internal.port}"
                self._prefix = internal.path.rstrip("/")
                self._token_path = (
                    self._prefix + "/realms/" + realm[2] + "/protocol/openid-connect/token"
                )
            self._admin_base = self._prefix + "/admin/realms/" + realm[2]
            self._credentials = urlencode(
                {
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret,
                }
            ).encode("ascii")
            self._timeout = timeout
            self._opener = opener or build_opener(
                ProxyHandler({}),
                _RejectRedirects(),
                HTTPSHandler(context=ssl.create_default_context()),
                *((HTTPHandler(),) if plain_http else ()),
            )
            self._token: str | None = None
            self._token_expiry = 0.0
        except (ValueError, OSError):
            raise ValueError("identity_admin_configuration") from None

    # -- low-level port (also satisfies authorization.default_admin.KeycloakPort) --

    def request(self, method: str, path: str, body: Any = None, *, expected: int = 200) -> Any:
        """One Admin REST exchange; ``path`` is origin-absolute like the admin API."""
        if (
            method not in ("GET", "POST", "PUT")
            or not isinstance(path, str)
            or not path.startswith("/")
            or ".." in path.split("/")
        ):
            raise IdentityAdminUnavailableError("identity_admin_request")
        if path.startswith("/admin/realms") and self._prefix and not path.startswith(self._prefix):
            path = self._prefix + path
        payload = None
        headers = {"Authorization": "Bearer " + self._authorization()}
        if body is not None:
            payload = json.dumps(body, separators=(",", ":")).encode("utf-8")
            headers["Content-Type"] = "application/json"
        status, encoded = self._exchange(method, self._origin + path, payload, headers, expected)
        if status != expected:
            raise _StatusError(status)
        if encoded is None or not encoded.strip():
            return None
        try:
            return json.loads(encoded.decode("utf-8"), object_pairs_hook=_unique)
        except (ValueError, UnicodeDecodeError, RecursionError):
            raise IdentityAdminUnavailableError("identity_admin_response") from None

    # -- public account operations --

    def find_by_username(self, username: str) -> KeycloakUser | None:
        if (
            not isinstance(username, str)
            or not 1 <= len(username) <= 256
            or any(ord(c) < 32 or ord(c) == 127 for c in username)
        ):
            raise AccountConflictError("account_username_invalid")
        try:
            rows = self.request(
                "GET",
                self._admin_base
                + "/users?"
                + urlencode({"username": username, "exact": "true", "max": 2}),
            )
        except _StatusError:
            raise IdentityAdminUnavailableError("identity_admin_unavailable") from None
        if not isinstance(rows, list):
            raise IdentityAdminUnavailableError("identity_admin_response")
        matches = [
            row
            for row in rows
            if isinstance(row, dict) and row.get("serviceAccountClientId") is None
        ]
        if len(matches) > 1 or len(rows) > 2:
            raise AccountConflictError("account_username_ambiguous")
        if not matches:
            return None
        user = _user(matches[0])
        if user is None or user.username != username:
            raise AccountConflictError("account_username_mismatch")
        return user

    def get(self, subject: str) -> KeycloakUser | None:
        try:
            row = self.request("GET", self._admin_base + "/users/" + quote(subject, safe=""))
        except _StatusError as error:
            if error.status == 404:
                return None
            raise IdentityAdminUnavailableError("identity_admin_unavailable") from None
        return _user(row)

    def create_user(
        self,
        username: str,
        password: SecretStr,
        attributes: dict[str, list[str]],
        *,
        display_name: str | None = None,
        email: str | None = None,
    ) -> str:
        if not isinstance(password, SecretStr):
            raise AccountConflictError("account_password_invalid")
        secret = password.get_secret_value()
        if not 1 <= len(secret) <= 4096:
            raise AccountConflictError("account_password_invalid")
        body = {
            "username": username,
            "enabled": True,
            "attributes": attributes,
            "credentials": [{"type": "password", "value": secret, "temporary": False}],
        }
        if display_name:
            first_name, last_name = _person_name_parts(display_name)
            body["firstName"] = first_name
            body["lastName"] = last_name
        if email:
            body["email"] = email
            body["emailVerified"] = False
        try:
            self.request("POST", self._admin_base + "/users", body, expected=201)
        except _StatusError as error:
            if error.status == 409:
                raise AccountConflictError("account_username_exists") from None
            raise IdentityAdminUnavailableError("identity_admin_unavailable") from None
        del secret
        user = self.find_by_username(username)
        if user is None or any(
            user.attributes.get(key) != tuple(values) for key, values in attributes.items()
        ):
            raise AccountConflictError("account_create_unconfirmed")
        return user.id

    def reset_password(self, subject: str, password: SecretStr) -> None:
        if not isinstance(password, SecretStr):
            raise AccountConflictError("account_password_invalid")
        secret = password.get_secret_value()
        if not 1 <= len(secret) <= 4096:
            raise AccountConflictError("account_password_invalid")
        try:
            self.request(
                "PUT",
                self._admin_base + "/users/" + quote(subject, safe="") + "/reset-password",
                {"type": "password", "value": secret, "temporary": False},
                expected=204,
            )
        except _StatusError as error:
            if error.status == 404:
                raise AccountNotFoundError("account_not_found") from None
            raise IdentityAdminUnavailableError("identity_admin_unavailable") from None
        finally:
            del secret

    def set_enabled(self, subject: str, enabled: bool) -> None:
        user = self.get(subject)
        if user is None:
            raise AccountNotFoundError("account_not_found")
        representation = self.request("GET", self._admin_base + "/users/" + quote(subject, safe=""))
        if not isinstance(representation, dict):
            raise IdentityAdminUnavailableError("identity_admin_response")
        representation["enabled"] = enabled is True
        try:
            self.request(
                "PUT",
                self._admin_base + "/users/" + quote(subject, safe=""),
                representation,
                expected=204,
            )
        except _StatusError as error:
            if error.status == 404:
                raise AccountNotFoundError("account_not_found") from None
            raise IdentityAdminUnavailableError("identity_admin_unavailable") from None

    # -- internals --

    def _authorization(self) -> str:
        now = monotonic()
        if self._token is None or now >= self._token_expiry - _TOKEN_LIFETIME_SLACK:
            self._token, self._token_expiry = self._fetch_token()
        return self._token

    def _fetch_token(self) -> tuple[str, float]:
        request = Request(
            self._origin + self._token_path,
            data=self._credentials,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        status, encoded = self._open(request)
        if status != 200 or encoded is None:
            raise IdentityAdminUnavailableError("identity_admin_unavailable")
        try:
            claims = json.loads(encoded.decode("utf-8"), object_pairs_hook=_unique)
        except (ValueError, UnicodeDecodeError, RecursionError):
            raise IdentityAdminUnavailableError("identity_admin_response") from None
        token = claims.get("access_token") if isinstance(claims, dict) else None
        expires = claims.get("expires_in") if isinstance(claims, dict) else None
        if (
            not isinstance(token, str)
            or not 1 <= len(token) <= 16384
            or re.fullmatch(r"[A-Za-z0-9._~+/\-]+=*", token) is None
            or claims.get("token_type") != "Bearer"
            or not isinstance(expires, (int, float))
            or isinstance(expires, bool)
            or not math.isfinite(expires)
            or expires <= _TOKEN_LIFETIME_SLACK
        ):
            raise IdentityAdminUnavailableError("identity_admin_response")
        return token, monotonic() + float(expires)

    def _exchange(
        self,
        method: str,
        url: str,
        payload: bytes | None,
        headers: dict[str, str],
        expected: int,
    ) -> tuple[int, bytes | None]:
        request = Request(url, data=payload, headers=headers, method=method)
        status, encoded = self._open(request)
        if status != expected:
            raise _StatusError(status)
        return status, encoded

    def _open(self, request: Request) -> tuple[int, bytes | None]:
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                status = response.status
                encoded = response.read(_MAX_BODY + 1)
                if len(encoded) > _MAX_BODY:
                    raise IdentityAdminUnavailableError("identity_admin_response")
                if status == 204 or status == 205 or not encoded:
                    return status, None
                if response.headers.get_content_type() != "application/json":
                    raise IdentityAdminUnavailableError("identity_admin_response")
                return status, encoded
        except HTTPError as error:
            try:
                error.read(_MAX_BODY + 1)
            finally:
                error.close()
            raise _StatusError(error.code) from None
        except (URLError, OSError, TimeoutError, ValueError) as error:
            if isinstance(error, IdentityAdminUnavailableError):
                raise
            raise IdentityAdminUnavailableError("identity_admin_unavailable") from None
