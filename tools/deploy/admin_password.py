"""Set the built-in admin's password through the Keycloak admin API (internal network only).

Run by `abp admin-password` in a one-shot container: the new password arrives on stdin (one line), the
bootstrap administrator secret in the environment (from a 0600 env file). Non-temporary, no required action."""

from __future__ import annotations

import os
import sys
from typing import Any
from urllib.parse import quote

from tools.deploy.init_identity import KeycloakHttp, wait_ready

LOGIN = "admin"


def validate(password: str) -> str:
    if not 8 <= len(password) <= 128 or any(
        ord(c) < 32 or ord(c) == 127 for c in password
    ):
        raise ValueError("密码长度必须为 8–128 个字符，且不能包含控制字符。")
    return password


def set_password(client: Any, realm: str, password: str) -> None:
    realm_path = f"/admin/realms/{quote(realm, safe='')}"
    users = client._call("GET", f"{realm_path}/users?username={LOGIN}&exact=true", None)
    if not users:
        raise ValueError("找不到内置管理员 admin。")
    user_id = quote(users[0]["id"], safe="")
    client._call(
        "PUT",
        f"{realm_path}/users/{user_id}/reset-password",
        {"type": "password", "value": password, "temporary": False},
        expected=204,
    )
    user = client._call("GET", f"{realm_path}/users/{user_id}", None)
    if user.get("requiredActions"):
        user["requiredActions"] = []
        client._call("PUT", f"{realm_path}/users/{user_id}", user, expected=204)


def main(env: dict[str, str] | None = None, stdin: Any = None) -> int:
    env = dict(os.environ) if env is None else env
    try:
        password = validate((stdin or sys.stdin).readline().rstrip("\r\n"))
        base = env["KEYCLOAK_INTERNAL_BASE_URL"]
        wait_ready(base, 60)
        client = KeycloakHttp(
            base,
            env.get("ABP_KEYCLOAK_BOOTSTRAP_USER", "bootstrap"),
            env["ABP_KEYCLOAK_BOOTSTRAP_PASSWORD"],
        )
        set_password(client, env.get("ABP_REALM", "abp"), password)
    except (ValueError, KeyError) as error:
        print(f"abp: {error}", file=sys.stderr)
        return 1
    print("abp: 管理员密码已更新")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
