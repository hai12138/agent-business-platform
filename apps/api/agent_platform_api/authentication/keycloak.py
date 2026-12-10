import os
from base64 import b64encode
from http.client import HTTPConnection, HTTPException, HTTPSConnection
from json import loads
from math import isfinite
from re import fullmatch
from ssl import create_default_context
from threading import Lock
from time import time
from typing import NoReturn, TypeGuard
from urllib.parse import quote_plus, urlencode, urlsplit

from .contract import (
    AuthenticatedExternalIdentity,
    AuthenticationError,
    IdentityProviderUnavailableError,
)


class KeycloakIntrospectionVerifier:
    """Introspect every access token against one operator-configured trusted issuer.

    There is no token cache, JWT decoding, discovery URL supplied by a caller, or
    fallback to unverified claims. The adapter returns no role or permission data.
    """

    def __init__(
        self,
        issuer: str,
        audience: str,
        client_id: str,
        client_secret: str,
        timeout: float = 5.0,
        *,
        allow_loopback_http: bool = False,
        internal_base_url: str | None = None,
    ) -> None:
        if (
            not _valid_issuer(issuer, allow_loopback_http)
            or not _valid_identifier(audience)
            or not _valid_identifier(client_id)
            or not _valid_identifier(client_secret)
            or not isfinite(timeout)
            or not 0 < timeout <= 30
        ):
            raise ValueError("Invalid authentication configuration")
        self._issuer = issuer
        self._audience = audience
        base = issuer.rstrip("/")
        if internal_base_url is not None:
            # Calls go to the internal URL; `iss` is still compared with the public issuer.
            parts_internal = urlsplit(internal_base_url)
            if (
                parts_internal.scheme not in ("http", "https")
                or not parts_internal.hostname
                or "/realms/" not in issuer
            ):
                raise ValueError("Invalid authentication configuration")
            base = (
                internal_base_url.rstrip("/")
                + "/realms/"
                + issuer.rstrip("/").rsplit("/realms/", 1)[1]
            )
        self._endpoint = base + "/protocol/openid-connect/token/introspect"
        credentials = f"{quote_plus(client_id)}:{quote_plus(client_secret)}".encode("ascii")
        self._authentication = "Basic " + b64encode(credentials).decode("ascii")
        self._timeout = timeout
        parts = urlsplit(self._endpoint)
        self._secure = parts.scheme == "https"
        self._host, self._port = parts.hostname or "", parts.port
        self._path = parts.path
        self._context = create_default_context()
        self._idle: list[HTTPConnection] = []
        self._lock = Lock()

    def _connection(self) -> tuple[HTTPConnection, bool]:
        with self._lock:
            if self._idle:
                return self._idle.pop(), True
        if self._secure:
            return (
                HTTPSConnection(
                    self._host, self._port, timeout=self._timeout, context=self._context
                ),
                False,
            )
        return HTTPConnection(self._host, self._port, timeout=self._timeout), False

    def _post_with_one_retry(
        self, body: bytes, headers: dict[str, str]
    ) -> tuple[int, str, str | None, bytes]:
        """One keep-alive POST; a second attempt only after a transport failure (no response)."""
        for attempt in (1, 2):
            connection, reused = self._connection()
            try:
                connection.request("POST", self._path, body=body, headers=headers)
                response = connection.getresponse()
                encoded = response.read(65537)
                result = (
                    response.status,
                    response.headers.get_content_type(),
                    response.headers.get("Content-Encoding"),
                    encoded,
                )
            except (OSError, HTTPException):
                connection.close()
                if attempt == 2:
                    raise
                continue
            if response.will_close or len(encoded) > 65536:
                connection.close()
            else:
                with self._lock:
                    if len(self._idle) < 4:
                        self._idle.append(connection)
                        connection = None  # type: ignore[assignment]
                if connection is not None:
                    connection.close()
            return result
        raise OSError  # pragma: no cover

    def verify(self, token: str) -> AuthenticatedExternalIdentity:
        if not 0 < len(token) <= 16384 or fullmatch(r"[A-Za-z0-9._~+/\-]+=*", token) is None:
            raise AuthenticationError()
        body = urlencode({"token": token, "token_type_hint": "access_token"}).encode("ascii")
        headers = {
            "Authorization": self._authentication,
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
            "Connection": "keep-alive",
        }
        try:
            status, content_type, encoding, encoded = self._post_with_one_retry(body, headers)
        except (OSError, HTTPException):
            raise IdentityProviderUnavailableError() from None
        if (
            status != 200
            or content_type != "application/json"
            or encoding not in (None, "identity")
        ):
            raise IdentityProviderUnavailableError()
        if len(encoded) > 65536:
            raise IdentityProviderUnavailableError()
        try:
            claims = loads(
                encoded.decode("utf-8"),
                object_pairs_hook=_unique_json_object,
                parse_constant=_reject_json_constant,
            )
        except (ValueError, RecursionError):
            raise IdentityProviderUnavailableError() from None
        if not isinstance(claims, dict):
            raise IdentityProviderUnavailableError()
        if claims.get("active") is not True:
            raise AuthenticationError()
        if claims.get("iss") != self._issuer or claims.get("token_type") != "Bearer":
            raise AuthenticationError()
        if "act" in claims or "cnf" in claims:
            # Neither delegation nor proof-of-possession has a verifier in this seam.
            raise AuthenticationError()
        expiration = claims.get("exp")
        now = time()
        if type(expiration) is not int or expiration <= now:
            raise AuthenticationError()
        for name in ("nbf", "iat"):
            if name in claims and (type(claims[name]) is not int or claims[name] > now):
                raise AuthenticationError()
        audience = claims.get("aud")
        audiences = [audience] if isinstance(audience, str) else audience
        if (
            not isinstance(audiences, list)
            or not all(_valid_identifier(value) for value in audiences)
            or self._audience not in audiences
        ):
            raise AuthenticationError()
        subject = claims.get("sub")
        if not _valid_identifier(subject):
            raise AuthenticationError()
        client_id = claims.get("client_id")
        if "client_id" in claims and not _valid_identifier(client_id):
            raise AuthenticationError()
        return AuthenticatedExternalIdentity(
            issuer=self._issuer, subject=subject, client_id=client_id
        )


def _valid_identifier(value: object) -> TypeGuard[str]:
    return (
        isinstance(value, str)
        and 0 < len(value) <= 1024
        and value.strip() == value
        and all(
            ord(character) >= 32
            and ord(character) != 127
            and not 0xD800 <= ord(character) <= 0xDFFF
            for character in value
        )
    )


def validate_keycloak_issuer(issuer: str) -> None:
    """Validate the production issuer consistently for composition and local bootstrap."""
    if not _valid_issuer(issuer, allow_loopback_http=False):
        raise ValueError("Invalid authentication configuration")


def _valid_issuer(issuer: str, allow_loopback_http: bool) -> bool:
    if (
        not 0 < len(issuer) <= 2048
        or "\\" in issuer
        or any(character.isspace() or ord(character) < 32 for character in issuer)
    ):
        return False
    try:
        parts = urlsplit(issuer)
        if (
            not parts.hostname
            or parts.username is not None
            or parts.password is not None
            or parts.query
            or parts.fragment
            or parts.port == 0
        ):
            return False
    except ValueError:
        return False
    if parts.scheme == "https":
        return True
    # A plain-HTTP installation (abp install --http) names its own http address as the issuer.
    if parts.scheme == "http" and os.environ.get("PLATFORM_INSECURE_HTTP") == "1":
        return True
    return allow_loopback_http and parts.scheme == "http" and parts.hostname in ("127.0.0.1", "::1")


def _unique_json_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Ambiguous JSON")
        result[key] = value
    return result


def _reject_json_constant(value: str) -> NoReturn:
    raise ValueError("Invalid JSON constant")
