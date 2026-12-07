"""Operator-only staged local identity initialization. Default is a public plan."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

from psycopg.conninfo import make_conninfo

from .identity_admin import HUMANS, KeycloakAdmin, create_realm_and_humans
from .initialize_identity import initialize
from .launch import PORTS, ROOT, SafeParser, approval_for_action, parse_local_launch_profile
from .local_state import read_private
from .preflight import _unique_object

ACTIONS = {
    "realm": "create_local_realm_and_named_humans",
    "bindings": "bind_local_humans_and_bootstrap_admin",
    "introspection": "configure_local_api_introspection",
}


def new_service_configuration(profile: dict[str, Any]) -> dict[str, str]:
    path = (
        ROOT
        / ".local/local-acceptance"
        / profile["resources"]["project"]
        / "services.env"
    )
    raw = read_private(path)
    result = {}
    for line in raw.decode().splitlines():
        match = re.fullmatch(r"(LOCAL_[A-Z_]+)='([^'\r\n$]*)'", line)
        if match is None or match[1] in result:
            raise ValueError("local_service_configuration_invalid")
        result[match[1]] = match[2]
    if (
        result.get("LOCAL_PLATFORM_DATABASE")
        != profile["resources"]["platform_database"]
    ):
        raise ValueError("local_service_configuration_mismatch")
    return result


def service_dsn(profile: dict[str, Any], values: dict[str, str]) -> str:
    return make_conninfo(
        host="127.0.0.1",
        port=PORTS["platform_database"],
        user="local_platform",
        dbname=profile["resources"]["platform_database"],
        password=values["LOCAL_PLATFORM_PASSWORD"],
        connect_timeout=5,
    )


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--profile", type=Path, required=True)
        parser.add_argument("--action", choices=("plan", *ACTIONS), default="plan")
        parser.add_argument("--operator-record", type=Path)
        args = parser.parse_args(argv)
        profile = parse_local_launch_profile(args.profile.read_text())
        if args.action == "plan":
            print(
                json.dumps(
                    {
                        "status": "PLAN_ONLY",
                        "humans": HUMANS,
                        "operations": ACTIONS,
                        "automatic_model_or_business_grants": False,
                    }
                )
            )
            return 0
        if (
            args.operator_record is None
            or "SSLKEYLOGFILE" in os.environ
            or any(key.startswith("PG") for key in os.environ)
        ):
            raise ValueError("explicit_safe_operator_record_required")
        approval = json.loads(
            args.operator_record.read_text(), object_pairs_hook=_unique_object
        )
        approval_for_action(
            approval, profile["resources"]["project"], ACTIONS[args.action]
        )
        if args.action == "introspection":
            from .introspection import configuration_path
            from .local_state import require_absent

            require_absent(configuration_path(profile))
        values = new_service_configuration(profile)
        admin = KeycloakAdmin(values["LOCAL_BOOTSTRAP_PASSWORD"])
        if args.action == "realm":
            result = create_realm_and_humans(admin, profile, approval)
        elif args.action == "introspection":
            from .introspection import configure

            configure(admin, profile, approval)
            result = {}  # never return or log configuration material
        else:
            sys.path.insert(0, str(ROOT / "apps/api"))
            dsn = service_dsn(profile, values)
            result = {
                name: str(identifier)
                for name, identifier in initialize(
                    dsn, profile, approval, admin
                ).items()
            }
        print(
            json.dumps(
                {
                    "status": "INITIALIZED_NOT_ACCEPTED",
                    "action": args.action,
                    "identities": result,
                }
            )
        )
        return 0
    except Exception:  # noqa: BLE001 -- no new service password/token/driver details in output
        print("local_identity_initialization_not_confirmed")
        return 2
