"""Explicit strict local API entry; validates target/security settings before TLS/app assembly."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from functools import partial
from pathlib import Path
from typing import Any

from .launch import (
    ISSUER,
    ORIGINS,
    ROOT,
    SafeParser,
    approval_for_action,
    parse_local_launch_profile,
)
from .preflight import _unique_object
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
        "PLATFORM_ANALYTICS_WRITER_DSN_FILE",
        "PLATFORM_ANALYTICS_READER_DSN_FILE",
        "BROWSER_SANDBOX_ENDPOINT",
        "BROWSER_OWN_HOSTS",
        "KEYCLOAK_ISSUER",
        "KEYCLOAK_AUDIENCE",
        "KEYCLOAK_INTROSPECTION_CLIENT_ID",
        "KEYCLOAK_INTROSPECTION_CLIENT_SECRET",
    }
)
BASE_KEYS = frozenset({"PATH", "HOME", "LANG", "LC_CTYPE", "TMPDIR", "SSL_CERT_FILE"})


def local_state_environment(
    profile: dict[str, Any], source: dict[str, str]
) -> dict[str, str]:
    from .initialize import new_service_configuration, service_dsn
    from .introspection import load

    configuration = load(profile)
    return api_environment(
        profile,
        source
        | {
            "PLATFORM_DATABASE_URL": service_dsn(
                profile, new_service_configuration(profile)
            ),
            "PLATFORM_AUTHORIZATION_ENVIRONMENT": "TEST",
            "KEYCLOAK_ISSUER": configuration["issuer"],
            "KEYCLOAK_AUDIENCE": configuration["client_id"],
            "KEYCLOAK_INTROSPECTION_CLIENT_ID": configuration["client_id"],
            "KEYCLOAK_INTROSPECTION_CLIENT_SECRET": configuration["client_secret"],
        }
        | analytics_environment()
        | browser_environment(source),
    )


def analytics_environment() -> dict[str, str]:
    """Process-analytics DSN files, offered only when both private files exist."""
    for base in (ROOT, *ROOT.parents):  # a release tree sits below the repository's .local
        directory = base / ".local/analytics"
        writer, reader = directory / "analytics-writer.dsn", directory / "analytics-reader.dsn"
        if writer.is_file() and reader.is_file():
            return {
                "PLATFORM_ANALYTICS_WRITER_DSN_FILE": str(writer),
                "PLATFORM_ANALYTICS_READER_DSN_FILE": str(reader),
            }
    return {}


def browser_environment(source: dict[str, str]) -> dict[str, str]:
    """The browser sandbox endpoint, offered only when the profile configures one (optional)."""
    return {
        key: source[key]
        for key in ("BROWSER_SANDBOX_ENDPOINT", "BROWSER_OWN_HOSTS")
        if source.get(key)
    }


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
        parser.add_argument("--local-state", action="store_true")
        parser.add_argument("--development-platform-access", action="store_true")
        parser.add_argument("--operator-record", type=Path)
        parser.add_argument("--provider-transport", choices=("real_provider",))
        parser.add_argument("--provider-snapshot", type=Path)
        parser.add_argument("--connection-probe-policy", type=Path)
        parser.add_argument("--model-execution-policy", type=Path)
        parser.add_argument("--model-usage-approvals", action="store_true")
        parser.add_argument("--dsh-artifact-manifest", type=Path)
        parser.add_argument("--credential-master-key-file", type=Path)
        parser.add_argument("--model-key-reveal", action="store_true")
        parser.add_argument("--workflow-engine-file", type=Path)
        parser.add_argument("--capability-runtime-file", type=Path)
        parser.add_argument(
            "--serve", action="store_true", help="internal closed-process entry"
        )
        args = parser.parse_args(argv)
        if args.development_platform_access and not args.local_state:
            raise ValueError("development_access_requires_local_state")
        if args.dsh_artifact_manifest is not None and (
            not args.local_state
            or (args.model_execution_policy is None and not args.model_usage_approvals)
            or args.connection_probe_policy is not None
            or args.provider_transport is not None
            or args.provider_snapshot is not None
        ):
            raise ValueError("dsh_explicit_model_policy_required")
        sys.path.insert(0, str(ROOT / "apps/api"))
        profile = parse_local_launch_profile(args.profile.read_text())
        if (
            args.provider_transport is not None or args.provider_snapshot is not None
        ) and (
            not args.local_state
            or args.provider_transport is None
            or args.provider_snapshot is None
        ):
            raise ValueError("explicit_provider_composition_required")
        provider_path: Path | None = args.provider_snapshot
        if args.credential_master_key_file is not None and not args.local_state:
            raise ValueError("persistent_credentials_require_local_state")
        if args.model_key_reveal and (
            not args.local_state or args.credential_master_key_file is None
        ):
            raise ValueError("persistent_credentials_required_for_reveal")
        if args.workflow_engine_file is not None and not args.local_state:
            raise ValueError("workflow_runtime_requires_local_state")
        if args.capability_runtime_file is not None and not args.local_state:
            raise ValueError("capability_runtime_requires_local_state")
        if (
            args.model_execution_policy is not None
            and args.connection_probe_policy is not None
        ) or (
            args.model_usage_approvals
            and (
                args.model_execution_policy is not None
                or args.connection_probe_policy is not None
            )
        ):
            raise ValueError("connection_probe_exclusive_configuration")
        if (
            args.connection_probe_policy is not None
            or args.model_execution_policy is not None
            or args.model_usage_approvals
        ) and (
            not args.local_state
            or args.provider_transport is not None
            or provider_path is not None
        ):
            raise ValueError("connection_probe_exclusive_configuration")
        if args.local_state:
            if (
                args.operator_record is None
                or "SSLKEYLOGFILE" in os.environ
                or any(key.startswith("PG") for key in os.environ)
                or any(key in os.environ for key in API_KEYS - BASE_KEYS)
            ):
                raise ValueError(
                    "explicit_unambiguous_local_api_configuration_required"
                )
            approval_for_action(
                json.loads(
                    args.operator_record.read_text(), object_pairs_hook=_unique_object
                ),
                profile["resources"]["project"],
                "start_local_api",
            )
            environment = {
                key: value for key, value in os.environ.items() if key in BASE_KEYS
            }
        else:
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
                ]
                + (
                    [
                        "--dsh-artifact-manifest",
                        str(args.dsh_artifact_manifest.absolute()),
                    ]
                    if args.dsh_artifact_manifest is not None
                    else []
                )
                + (
                    [
                        "--local-state",
                        "--operator-record",
                        str(args.operator_record.resolve()),
                    ]
                    if args.local_state
                    else []
                )
                + (
                    [
                        "--credential-master-key-file",
                        str(args.credential_master_key_file.absolute()),
                    ]
                    if args.credential_master_key_file is not None
                    else []
                )
                + (["--model-key-reveal"] if args.model_key_reveal else [])
                + (
                    ["--development-platform-access"]
                    if args.development_platform_access
                    else []
                )
                + (
                    ["--workflow-engine-file", str(args.workflow_engine_file.absolute())]
                    if args.workflow_engine_file is not None
                    else []
                )
                + (
                    [
                        "--capability-runtime-file",
                        str(args.capability_runtime_file.absolute()),
                    ]
                    if args.capability_runtime_file is not None
                    else []
                )
                + (
                    ["--model-usage-approvals"]
                    if args.model_usage_approvals
                    else [
                        "--model-execution-policy"
                        if args.model_execution_policy is not None
                        else "--connection-probe-policy",
                        str(
                            (
                                args.model_execution_policy
                                or args.connection_probe_policy
                            ).absolute()
                        ),
                    ]
                    if args.connection_probe_policy is not None
                    or args.model_execution_policy is not None
                    else []
                )
                + (
                    [
                        "--provider-transport",
                        args.provider_transport,
                        "--provider-snapshot",
                        str(provider_path.absolute()),
                    ]
                    if args.provider_transport and provider_path is not None
                    else []
                ),
                env=environment,
                cwd=ROOT,
                check=False,
            ).returncode
        # macOS injects this process-local text-encoding key even when exec receives
        # the closed environment above. Discard only that key in the isolated child;
        # do not admit it to either allowlist or relax other unexpected-key checks.
        if sys.flags.isolated and sys.platform == "darwin":
            os.environ.pop("__CF_USER_TEXT_ENCODING", None)
        if not sys.flags.isolated or set(os.environ) - (
            BASE_KEYS if args.local_state else API_KEYS
        ):
            raise ValueError("closed_api_environment_required")
        dsh_artifact = None
        if args.dsh_artifact_manifest is not None:
            from agent_platform_api.provider_execution.dsh_transport import (
                DshArtifactConfiguration,
            )

            dsh_artifact = DshArtifactConfiguration.from_manifest(
                args.dsh_artifact_manifest.absolute()
            )
        if args.model_execution_policy is not None and not args.model_usage_approvals:
            from agent_platform_api.provider_execution.configured_model_file import (
                ModelExecutionPolicyReader,
            )

            if (
                ModelExecutionPolicyReader(
                    args.model_execution_policy.absolute()
                ).read()
                is None
            ):
                raise ValueError("model_execution_policy_unavailable")
        if args.credential_master_key_file is not None:
            from agent_platform_api.model_credentials.key_file import MasterKeyFile

            MasterKeyFile(args.credential_master_key_file.absolute()).read()
        if args.connection_probe_policy is not None:
            from agent_platform_api.provider_execution.probe_policy_file import (
                ConnectionProbePolicyReader,
            )

            if (
                ConnectionProbePolicyReader(
                    args.connection_probe_policy.absolute()
                ).read()
                is None
            ):
                raise ValueError("connection_probe_policy_unavailable")
        reader = None
        if args.provider_transport and provider_path is not None:
            from agent_platform_api.provider_execution.snapshot import (
                OperatorSnapshotReader,
            )

            reader = OperatorSnapshotReader(
                provider_path.absolute(),
                profile["resources"]["project"],
                transport="real_provider",
            )
            if reader.read() is None:
                raise ValueError("provider_real_snapshot_required")
        engine_settings = None
        if args.workflow_engine_file is not None:
            from .workflow_engine import read_workflow_engine_file

            engine_settings = read_workflow_engine_file(args.workflow_engine_file.absolute())
        capability_settings = None
        if args.capability_runtime_file is not None:
            from .capability_runtime import read_capability_runtime_file

            capability_settings = read_capability_runtime_file(
                args.capability_runtime_file.absolute()
            )
        if args.local_state:
            # Only the isolated child reads private state. No secret in child argv/initial env.
            os.environ.update(local_state_environment(profile, environment))
        if capability_settings is not None:
            from .capability_runtime import capability_runtime_environment

            os.environ.update(capability_runtime_environment(capability_settings))
        from agent_platform_api.local_credential_server import configured_server

        server_factory = (
            partial(configured_server, model_credential_reveal_enabled=True)
            if args.model_key_reveal
            else configured_server
        )
        server_factory = partial(server_factory, notification_runtime_enabled=True)
        if args.development_platform_access:
            server_factory = partial(server_factory, development_platform_access=True)
        if dsh_artifact is not None:
            server_factory = partial(server_factory, dsh_artifact=dsh_artifact)
        workflow: dict[str, Any] = {}
        if engine_settings is not None:
            from .workflow_engine import workflow_runtime

            workflow = {
                "workflow_runtime": workflow_runtime(
                    os.environ["PLATFORM_DATABASE_URL"], engine_settings
                )
            }

        # Same shared memory store, no reload, proxy trust, migration or automatic grant.
        if reader is None:
            server = server_factory(
                ORIGINS["api"],
                str(certificate),
                str(private_key),
                **(
                    {
                        "credential_master_key_file": args.credential_master_key_file.absolute()
                    }
                    if args.credential_master_key_file is not None
                    else {}
                ),
                **(
                    {"model_execution_policy": args.model_execution_policy.absolute()}
                    if args.model_execution_policy is not None
                    else {
                        "connection_probe_policy": args.connection_probe_policy.absolute()
                    }
                    if args.connection_probe_policy is not None
                    else {}
                ),
                **(
                    {"model_usage_approvals": True}
                    if args.model_usage_approvals
                    else {}
                ),
                **workflow,
            )
        else:
            from agent_platform_api.provider_execution.runtime import (
                ProviderRuntimeConfiguration,
            )
            from agent_platform_api.provider_execution.transport import (
                AdmittedHTTPStransport,
            )

            server = server_factory(
                ORIGINS["api"],
                str(certificate),
                str(private_key),
                provider_runtime=ProviderRuntimeConfiguration(
                    os.environ["PLATFORM_DATABASE_URL"],
                    reader,
                    AdmittedHTTPStransport(),
                    transport_mode="real_provider",
                ),
                **(
                    {
                        "credential_master_key_file": args.credential_master_key_file.absolute()
                    }
                    if args.credential_master_key_file is not None
                    else {}
                ),
                **workflow,
            )
        server.run()
        return 0 if server.started else 2
    except Exception:  # noqa: BLE001 -- redact private configuration/driver exceptions
        print("local_acceptance_api_unavailable")
        return 2
