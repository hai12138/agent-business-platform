"""Deployment hook; caller supplies an authenticated Keycloak admin port.

No public HTTP bootstrap, reset endpoint or automatic retry. The durable
non-secret setup ID proves ownership across Keycloak/Platform partial failure.
The single built-in account uses the documented initial password, is not
temporary and carries no required actions; deployments must change it.
"""

from typing import Any, Protocol
from urllib.parse import quote, urlencode, urlsplit
from uuid import UUID

from agent_platform_api.persistence.installation_admin import AdminSetup

BUILTIN_ADMIN_USERNAME = "admin"
BUILTIN_ADMIN_PASSWORD = "admin123"


class SetupRepository(Protocol):
    def reserve(self, issuer: str, environment: str) -> AdminSetup: ...
    def record_identity(self, setup: AdminSetup, subject: str) -> AdminSetup: ...
    def complete(self, setup: AdminSetup) -> AdminSetup: ...


class KeycloakPort(Protocol):
    def request(self, method: str, path: str, body: Any = None, *, expected: int = 200) -> Any: ...


class DefaultAdminInitializer:
    def __init__(self, repository: SetupRepository, keycloak: KeycloakPort) -> None:
        self.repository, self.keycloak = repository, keycloak

    def initialize(
        self, *, issuer: str, realm: str, environment: str, allow_http: bool = False
    ) -> AdminSetup:
        parsed = urlsplit(issuer)
        if (
            parsed.scheme not in ("https", "http" if allow_http else "https")
            or not parsed.hostname
            or parsed.username
            or parsed.password
            or parsed.query
            or parsed.fragment
            or not parsed.path.endswith("/realms/" + realm)
            or not realm
            or "/" in realm
        ):
            raise ValueError("explicit_trusted_keycloak_realm_required")
        try:
            setup = self.repository.reserve(issuer, environment)
            path = "/admin/realms/" + quote(realm, safe="")
            realm_state = self.keycloak.request("GET", path)
            if (
                not isinstance(realm_state, dict)
                or realm_state.get("realm") != realm
                or realm_state.get("enabled") is not True
            ):
                raise ValueError("realm_unavailable")

            def find() -> dict[str, Any] | None:
                rows = self.keycloak.request(
                    "GET",
                    path + "/users?" + urlencode({"username": "admin", "exact": "true", "max": 2}),
                )
                if not isinstance(rows, list) or len(rows) > 1:
                    raise ValueError("admin_ambiguous")
                if not rows:
                    return None
                row = rows[0]
                if (
                    not isinstance(row, dict)
                    or row.get("username") != "admin"
                    or row.get("enabled") is not True
                    or row.get("serviceAccountClientId") is not None
                    or row.get("attributes", {}).get("platform_setup_id") != [str(setup.id)]
                ):
                    raise ValueError("admin_identity_collision")
                if str(UUID(row.get("id", ""))) != row["id"]:
                    raise ValueError("admin_subject_invalid")
                return row

            row = find()
            if row is None:
                if setup.stage != "reserved":
                    raise ValueError("recorded_admin_missing")
                # Fixed documented initial credential; supplied once in memory to
                # the supported Keycloak API, never journaled or logged.
                self.keycloak.request(
                    "POST",
                    path + "/users",
                    {
                        "username": BUILTIN_ADMIN_USERNAME,
                        "enabled": True,
                        "attributes": {
                            "platform_setup_id": [str(setup.id)],
                            "platform_builtin_admin": ["true"],
                        },
                        "credentials": [
                            {
                                "type": "password",
                                "value": BUILTIN_ADMIN_PASSWORD,
                                "temporary": False,
                            }
                        ],
                    },
                    expected=201,
                )
                row = find()
                if row is None:
                    raise ValueError("admin_create_unconfirmed")
            if setup.external_subject is not None and setup.external_subject != row["id"]:
                raise ValueError("admin_binding_conflict")
            if setup.stage == "reserved":
                setup = self.repository.record_identity(setup, row["id"])
            return self.repository.complete(setup)
        except Exception:
            # No remote response or transport exception can escape.
            raise ValueError("default_admin_setup_not_confirmed_inspect_before_retry") from None
