"""One-shot, idempotent identity initialisation for a container installation.

Creates (when absent) the realm, the public web client, the API introspection client, the identity-admin
and account-label-reader service clients (service accounts with the realm-management roles the platform
documents) and writes their secrets under the secrets directory; then runs the platform's own
DefaultAdminInitializer so the built-in admin is created by the same code path as everywhere else.

Environment: ABP_PUBLIC_BASE_URL, KEYCLOAK_INTERNAL_BASE_URL (e.g. http://keycloak:8080/auth), ABP_REALM
(default abp), ABP_WEB_CLIENT_ID (abp-web), ABP_API_CLIENT_ID (abp-api), ABP_KEYCLOAK_BOOTSTRAP_USER
(default bootstrap), ABP_KEYCLOAK_BOOTSTRAP_PASSWORD, PLATFORM_ADMIN_DSN, ABP_SECRETS_DIR
(default /run/abp/secrets)."""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlencode, urlsplit

IDENTITY_ADMIN_CLIENT = "platform-identity-admin"
ACCOUNT_READER_CLIENT = "platform-account-label-reader"
IDENTITY_ADMIN_ROLES = ("manage-users", "view-users", "query-users")
ACCOUNT_READER_ROLES = ("view-users", "query-users")


class KeycloakHttp:
    """Admin REST over the internal base URL, authenticated with the bootstrap administrator."""

    def __init__(self, base: str, user: str, password: str) -> None:
        self.base = base.rstrip("/")
        self.prefix = urlsplit(self.base).path.rstrip("/")
        form = urlencode(
            {
                "grant_type": "password",
                "client_id": "admin-cli",
                "username": user,
                "password": password,
            }
        ).encode()
        token = self._call(
            "POST", "/realms/master/protocol/openid-connect/token", form, False
        )
        self.token = token["access_token"]

    def _call(
        self, method: str, path: str, body: Any, auth: bool = True, expected: int = 200
    ) -> Any:
        data = (
            body
            if isinstance(body, bytes)
            else (None if body is None else json.dumps(body).encode())
        )
        headers = {"Accept": "application/json"}
        if auth:
            headers["Authorization"] = "Bearer " + self.token
        if data is not None:
            headers["Content-Type"] = (
                "application/x-www-form-urlencoded"
                if isinstance(body, bytes)
                else "application/json"
            )
        request = urllib.request.Request(
            self.base + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                raw = response.read()
                if response.status != expected:
                    raise ValueError(f"keycloak_status_{response.status}")
        except urllib.error.HTTPError as error:
            if error.code == expected:
                return None
            raise ValueError(f"keycloak_status_{error.code}") from None
        return json.loads(raw) if raw else None

    def request(
        self, method: str, path: str, body: Any = None, *, expected: int = 200
    ) -> Any:
        """Port used by DefaultAdminInitializer (paths are origin-absolute admin paths)."""
        if (
            self.prefix
            and path.startswith("/admin/")
            and not path.startswith(self.prefix)
        ):
            path = self.prefix + path
        if self.prefix and path.startswith(self.prefix):
            path = path[len(self.prefix) :]
        return self._call(method, path, body, True, expected)

    def exists(self, path: str) -> bool:
        try:
            self._call("GET", path, None)
            return True
        except ValueError as error:
            if str(error) == "keycloak_status_404":
                return False
            raise


def wait_ready(base: str, seconds: int = 180) -> None:
    deadline = time.monotonic() + seconds
    while True:
        try:
            with urllib.request.urlopen(base.rstrip("/") + "/realms/master", timeout=5):
                return
        except (OSError, urllib.error.URLError):
            if time.monotonic() > deadline:
                raise
            time.sleep(3)


def realm_representation(realm: str, insecure_http: bool = False) -> dict[str, Any]:
    return {
        "realm": realm,
        "displayName": "Agent业务产出平台",
        "enabled": True,
        "internationalizationEnabled": True,
        "supportedLocales": ["zh-CN", "en"],
        "defaultLocale": "zh-CN",
        "sslRequired": "none" if insecure_http else "external",
        "registrationAllowed": False,
        "resetPasswordAllowed": False,
        "rememberMe": False,
    }


def client_representations(
    public: str, web_id: str, api_id: str
) -> list[dict[str, Any]]:
    return [
        {
            "clientId": web_id,
            "protocol": "openid-connect",
            "enabled": True,
            "publicClient": True,
            "standardFlowEnabled": True,
            "implicitFlowEnabled": False,
            "directAccessGrantsEnabled": False,
            "serviceAccountsEnabled": False,
            "redirectUris": [public + "/login"],
            "webOrigins": [public],
            "attributes": {
                "pkce.code.challenge.method": "S256",
                "login_theme": "agent-business-platform",
            },
            "protocolMappers": [
                {
                    "name": "api-audience",
                    "protocol": "openid-connect",
                    "protocolMapper": "oidc-audience-mapper",
                    "config": {
                        "included.client.audience": api_id,
                        "access.token.claim": "true",
                        "id.token.claim": "false",
                    },
                }
            ],
        },
        {
            "clientId": api_id,
            "protocol": "openid-connect",
            "enabled": True,
            "publicClient": False,
            "clientAuthenticatorType": "client-secret",
            "standardFlowEnabled": False,
            "implicitFlowEnabled": False,
            "directAccessGrantsEnabled": False,
            "serviceAccountsEnabled": False,
        },
        *(
            {
                "clientId": name,
                "protocol": "openid-connect",
                "enabled": True,
                "publicClient": False,
                "clientAuthenticatorType": "client-secret",
                "standardFlowEnabled": False,
                "implicitFlowEnabled": False,
                "directAccessGrantsEnabled": False,
                "serviceAccountsEnabled": True,
            }
            for name in (IDENTITY_ADMIN_CLIENT, ACCOUNT_READER_CLIENT)
        ),
    ]


def write_secret(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".new")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(text)
    os.replace(tmp, path)


def ensure_client(
    admin: KeycloakHttp, realm: str, representation: dict[str, Any]
) -> str:
    base = f"/admin/realms/{quote(realm, safe='')}/clients"
    found = admin._call(
        "GET", base + "?" + urlencode({"clientId": representation["clientId"]}), None
    )
    if not found:
        admin._call("POST", base, representation, expected=201)
        found = admin._call(
            "GET",
            base + "?" + urlencode({"clientId": representation["clientId"]}),
            None,
        )
    return str(found[0]["id"])


def client_secret(admin: KeycloakHttp, realm: str, client_uuid: str) -> str:
    path = f"/admin/realms/{quote(realm, safe='')}/clients/{client_uuid}/client-secret"
    value = admin._call("GET", path, None)
    if not value or not value.get("value"):
        value = admin._call("POST", path, None)
    return str(value["value"])


def grant_roles(
    admin: KeycloakHttp, realm: str, client_uuid: str, roles: tuple[str, ...]
) -> None:
    root = f"/admin/realms/{quote(realm, safe='')}"
    account = admin._call(
        "GET", f"{root}/clients/{client_uuid}/service-account-user", None
    )
    management = admin._call(
        "GET", f"{root}/clients?" + urlencode({"clientId": "realm-management"}), None
    )
    management_id = management[0]["id"]
    wanted = [
        admin._call("GET", f"{root}/clients/{management_id}/roles/{role}", None)
        for role in roles
    ]
    admin._call(
        "POST",
        f"{root}/users/{account['id']}/role-mappings/clients/{management_id}",
        wanted,
        expected=204,
    )


def run(env: dict[str, str]) -> None:
    public = env["ABP_PUBLIC_BASE_URL"].rstrip("/")
    base = env["KEYCLOAK_INTERNAL_BASE_URL"]
    realm = env.get("ABP_REALM", "abp")
    web_id = env.get("ABP_WEB_CLIENT_ID", "abp-web")
    api_id = env.get("ABP_API_CLIENT_ID", "abp-api")
    secrets_dir = Path(env.get("ABP_SECRETS_DIR", "/run/abp/secrets"))
    insecure_http = env.get("ABP_INSECURE_HTTP") == "1"
    wait_ready(base)
    admin = KeycloakHttp(
        base,
        env.get("ABP_KEYCLOAK_BOOTSTRAP_USER", "bootstrap"),
        env["ABP_KEYCLOAK_BOOTSTRAP_PASSWORD"],
    )
    if not admin.exists(f"/admin/realms/{quote(realm, safe='')}"):
        admin._call(
            "POST", "/admin/realms", realm_representation(realm, insecure_http), expected=201
        )
    # applied on every run, so an upgrade between HTTP and HTTPS installs switches the realm too
    realm_path = f"/admin/realms/{quote(realm, safe='')}"
    current = admin._call("GET", realm_path, None)
    wanted_ssl = "none" if insecure_http else "external"
    if current.get("sslRequired") != wanted_ssl:
        admin._call("PUT", realm_path, {**current, "sslRequired": wanted_ssl})
    profile_path = f"/admin/realms/{quote(realm, safe='')}/users/profile"
    user_profile = admin._call("GET", profile_path, None)
    changed = user_profile.get("unmanagedAttributePolicy") != "ADMIN_EDIT"
    # platform_setup_id / platform_managed are unmanaged user attributes written through the Admin API.
    user_profile["unmanagedAttributePolicy"] = "ADMIN_EDIT"
    for attribute in user_profile.get("attributes", []):
        # The built-in admin has no email or name: Keycloak must not demand them at first login.
        if (
            attribute.get("name") in ("email", "firstName", "lastName")
            and "required" in attribute
        ):
            del attribute["required"]
            changed = True
    if changed:
        admin._call("PUT", profile_path, user_profile)
    ids: dict[str, str] = {}
    for representation in client_representations(public, web_id, api_id):
        ids[representation["clientId"]] = ensure_client(admin, realm, representation)
    issuer = f"{public}/auth/realms/{realm}"
    write_secret(
        secrets_dir / "api-client-secret", client_secret(admin, realm, ids[api_id])
    )
    for name, roles, filename in (
        (IDENTITY_ADMIN_CLIENT, IDENTITY_ADMIN_ROLES, "identity-admin.json"),
        (ACCOUNT_READER_CLIENT, ACCOUNT_READER_ROLES, "account-label-reader.json"),
    ):
        grant_roles(admin, realm, ids[name], roles)
        write_secret(
            secrets_dir / filename,
            json.dumps(
                {
                    "enabled": True,
                    "issuer": issuer,
                    "client_id": name,
                    "client_secret": client_secret(admin, realm, ids[name]),
                }
            ),
        )
    sys.path[:0] = [
        "/opt/abp/app",
        str(Path(__file__).resolve().parents[2] / "apps/api"),
    ]
    from agent_platform_api.authorization.default_admin import DefaultAdminInitializer
    from agent_platform_api.persistence.installation_admin import (
        InstallationAdminRepository,
    )

    DefaultAdminInitializer(
        InstallationAdminRepository(env["PLATFORM_ADMIN_DSN"]), admin
    ).initialize(
        issuer=issuer, realm=realm, environment="TEST", allow_http=insecure_http
    )


def main() -> int:
    try:
        run(dict(os.environ))
    except Exception as error:  # noqa: BLE001 -- finite diagnostic, no secrets
        print(f"init_identity failed: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print("identity initialised")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
