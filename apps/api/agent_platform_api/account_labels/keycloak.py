"""Dedicated exact-user reader; account observations never resolve platform identity."""

import math
import re
import unicodedata
from time import monotonic
from urllib.parse import quote, urlencode, urlsplit

from agent_platform_api.authentication.keycloak import validate_keycloak_issuer
from agent_platform_api.provider_execution.deadline import NetworkDeadline

from .domain import username
from .transport import AccountLabelTransport


def _subject(value: str) -> bool:
    return (
        isinstance(value, str)
        and 0 < len(value) <= 1024
        and value == value.strip()
        and value not in {".", ".."}
        and not any(c in value for c in "/\\%?#")
        and not any(unicodedata.category(c) in {"Cc", "Cf", "Cs"} for c in value)
    )


class KeycloakAccountReader:
    def __init__(
        self,
        issuer: str,
        client_id: str,
        client_secret: str,
        *,
        internal_base_url: str | None = None,
    ) -> None:
        try:
            validate_keycloak_issuer(issuer)
            target = urlsplit(issuer)
            realm = re.fullmatch(r"((?:/[A-Za-z0-9._~-]+)*)/realms/([A-Za-z0-9._~-]+)", target.path)
            if (
                realm is None
                or any(p in {".", ".."} for p in target.path.split("/"))
                or not isinstance(client_id, str)
                or re.fullmatch(r"[A-Za-z0-9._:-]{1,256}", client_id) is None
                or not isinstance(client_secret, str)
                or re.fullmatch(r"[\x21-\x7e]{1,4096}", client_secret) is None
                or target.hostname is None
            ):
                raise ValueError
            self._token_path = target.path + "/protocol/openid-connect/token"
            self._users_path = realm[1] + "/admin/realms/" + realm[2] + "/users/"
            host, port, plain_http = target.hostname, target.port or 443, False
            if internal_base_url is not None:
                # Calls go to the internal URL (plain HTTP only there); `issuer` stays public.
                internal = urlsplit(internal_base_url)
                if internal.scheme not in ("http", "https") or internal.hostname is None:
                    raise ValueError
                prefix = internal.path.rstrip("/")
                host, plain_http = internal.hostname, internal.scheme == "http"
                port = internal.port or (80 if plain_http else 443)
                self._token_path = prefix + "/realms/" + realm[2] + "/protocol/openid-connect/token"
                self._users_path = prefix + "/admin/realms/" + realm[2] + "/users/"
            self._credentials = urlencode(
                {
                    "grant_type": "client_credentials",
                    "client_id": client_id,
                    "client_secret": client_secret,
                }
            ).encode("ascii")
            # TLS/CA preparation is deliberately before any batch starts its clock.
            self._transport = AccountLabelTransport(host, port, plain_http=plain_http)
        except (ValueError, OSError):
            raise ValueError("account_reader_configuration") from None

    def read(self, subjects: tuple[str, ...], deadline: float) -> dict[str, str | None]:
        remaining = deadline - monotonic()
        if (
            not math.isfinite(remaining)
            or remaining <= 0
            or not 1 <= len(subjects) <= 10
            or any(not _subject(value) for value in subjects)
            or len(set(subjects)) != len(subjects)
        ):
            return {}
        budget = NetworkDeadline(min(5.0, remaining))
        values: dict[str, str | None] = dict.fromkeys(subjects)
        try:
            budget.limit(deadline)
            token_result = self._transport.exchange(
                "POST",
                self._token_path,
                self._credentials,
                {"Content-Type": "application/x-www-form-urlencoded"},
                budget,
            )
            budget.remaining()
            token = token_result.get("access_token")
            if (
                not isinstance(token, str)
                or not 1 <= len(token) <= 16384
                or re.fullmatch(r"[A-Za-z0-9._~+/\-]+=*", token) is None
                or token_result.get("token_type") != "Bearer"
            ):
                return {}
            for subject in subjects:
                budget.remaining()
                try:
                    result = self._transport.exchange(
                        "GET",
                        self._users_path + quote(subject, safe=""),
                        None,
                        {"Authorization": "Bearer " + token},
                        budget,
                    )
                except (ValueError, OSError):
                    continue
                budget.remaining()
                if (
                    isinstance(result.get("id"), str)
                    and result["id"] == subject
                    and result.get("enabled") is True
                    and result.get("serviceAccountClientId") is None
                ):
                    values[subject] = username(result.get("username"))
            budget.remaining()
            return values
        except (ValueError, OSError):
            return {}
        finally:
            budget.close()
