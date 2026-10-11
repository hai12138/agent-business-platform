"""Explicit fresh-deployment admin hook; default invocation is plan-only."""

import getpass
import json
import os
import sys
from pathlib import Path

from .identity_admin import REALM, KeycloakAdmin
from .initialize import new_service_configuration, service_dsn
from .launch import (
    ISSUER,
    ROOT,
    SafeParser,
    approval_for_action,
    parse_local_launch_profile,
)
from .target import validate_database


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--profile", type=Path, required=True)
        parser.add_argument("--execute", action="store_true")
        parser.add_argument("--operator-record", type=Path)
        args = parser.parse_args(argv)
        profile = parse_local_launch_profile(args.profile.read_text())
        if not args.execute:
            print(
                "PLAN_ONLY: fresh deployment admin, operator password, mandatory first-login change; no existing-account reset."
            )
            return 0
        if (
            args.operator_record is None
            or not sys.stdin.isatty()
            or "SSLKEYLOGFILE" in os.environ
        ):
            raise ValueError("explicit_operator_and_password_ui_required")
        record = json.loads(args.operator_record.read_text())
        approval_for_action(
            record, profile["resources"]["project"], "initialize_default_admin"
        )
        sys.path.insert(0, str(ROOT / "apps/api"))
        from agent_platform_api.authorization.default_admin import (
            DefaultAdminInitializer,
        )
        from agent_platform_api.persistence.installation_admin import (
            InstallationAdminRepository,
        )
        from pydantic import SecretStr

        values = new_service_configuration(profile)
        dsn = service_dsn(profile, values)
        validate_database(dsn, profile, dict(os.environ))

        def password() -> SecretStr:
            first = getpass.getpass(
                "Initial admin password (first login must change it): "
            )
            if first != getpass.getpass("Confirm initial password: "):
                raise ValueError("password_confirmation_failed")
            return SecretStr(first)

        result = DefaultAdminInitializer(
            InstallationAdminRepository(dsn),
            KeycloakAdmin(values["LOCAL_BOOTSTRAP_PASSWORD"]),
        ).initialize(issuer=ISSUER, realm=REALM, environment="TEST", password=password)
        print(
            json.dumps(
                {
                    "status": result.stage,
                    "platform_user_id": str(result.platform_user_id),
                }
            )
        )
        return 0
    except Exception:  # noqa: BLE001 -- secret-safe operator error boundary
        print("default_admin_setup_not_confirmed_inspect_before_retry", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
