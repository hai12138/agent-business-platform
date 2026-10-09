"""Explicit strict local API entry; validates target/security settings before TLS/app assembly."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from .launch import ISSUER, ORIGINS, ROOT, SafeParser, parse_local_launch_profile
from .tls_paths import validate_tls_paths

API_KEYS = frozenset(
    {
        "PATH",
        "HOME",
        "LANG",
        "LC_CTYPE",
        "TMPDIR",
        "SSL_CERT_FILE",
        "PLATFORM_DATABASE_URL",
        "PLATFORM_AUTHORIZATION_ENVIRONMENT",
        "KEYCLOAK_ISSUER",
        "KEYCLOAK_AUDIENCE",
        "KEYCLOAK_INTROSPECTION_CLIENT_ID",
        "KEYCLOAK_INTROSPECTION_CLIENT_SECRET",
    }
)


def api_environment(profile: dict[str, Any], source: dict[str, str]) -> dict[str, str]:
    validate_api_environment(profile, source)
    return {key: value for key, value in source.items() if key in API_KEYS}


def validate_api_environment(
    profile: dict[str, Any], environment: dict[str, str]
) -> None:
    from psycopg.conninfo import conninfo_to_dict

    profile = parse_local_launch_profile(json.dumps(profile))
    target = conninfo_to_dict(environment.get("PLATFORM_DATABASE_URL", ""))
    if (
        "SSLKEYLOGFILE" in environment
        or any(key.startswith("PG") for key in environment)
        or set(target)
        - {"host", "port", "dbname", "user", "password", "connect_timeout"}
        or target.get("host") != "127.0.0.1"
        or target.get("port") != "55434"
        or target.get("dbname") != profile["resources"]["platform_database"]
        or target.get("user") != "local_platform"
        or not target.get("password")
        or environment.get("KEYCLOAK_ISSUER") != ISSUER
        or environment.get("KEYCLOAK_AUDIENCE") != "local-acceptance-api"
        or environment.get("KEYCLOAK_INTROSPECTION_CLIENT_ID") != "local-acceptance-api"
        or environment.get("PLATFORM_AUTHORIZATION_ENVIRONMENT") != "TEST"
        or not environment.get("KEYCLOAK_INTROSPECTION_CLIENT_SECRET")
    ):
        raise ValueError("explicit_local_api_configuration_required")


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--profile", type=Path, required=True)
        parser.add_argument("--certificate", type=Path, required=True)
        parser.add_argument("--private-key", type=Path, required=True)
        parser.add_argument(
            "--serve", action="store_true", help="internal closed-process entry"
        )
        args = parser.parse_args(argv)
        sys.path.insert(0, str(ROOT / "apps/api"))
        profile = parse_local_launch_profile(args.profile.read_text())
        environment = api_environment(profile, dict(os.environ))
        certificate, private_key = validate_tls_paths(
            args.certificate, args.private_key
        )
        if not args.serve:
            return subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-B",
                    str(ROOT / "tools/arm64_dev.py"),
                    "local-acceptance-api",
                    "--serve",
                    "--profile",
                    str(args.profile.resolve()),
                    "--certificate",
                    str(certificate),
                    "--private-key",
                    str(private_key),
                ],
                env=environment,
                cwd=ROOT,
                check=False,
            ).returncode
        if not sys.flags.isolated or set(os.environ) - API_KEYS:
            raise ValueError("closed_api_environment_required")
        from agent_platform_api.local_credential_server import configured_server

        # Same shared memory store, no reload, proxy trust, migration or automatic grant.
        # Provider/Analyst worker composition is a separate unfinished integration.
        server = configured_server(ORIGINS["api"], str(certificate), str(private_key))
        server.run()
        return 0 if server.started else 2
    except Exception:  # noqa: BLE001 -- redact private configuration/driver exceptions
        print("local_acceptance_api_unavailable")
        return 2
