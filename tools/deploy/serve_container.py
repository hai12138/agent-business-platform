"""Container entry: `serve_container.py {candidate|worker} --profile <container profile>`.

Reuses the real platform composition (tools.local_runtime.serve.install_composition) but not the
local launcher (tools.local_acceptance api.main, operator record, Darwin gates, closed-environment
re-exec). The server is built through the same patched `configured_server` with the keyword
arguments api.main passes in the local runtime, and TLS is the platform's own (internal CA)."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "apps/api"))
sys.path.insert(0, str(ROOT / "services/workflow-adapter"))

from tools.local_runtime import profile as runtime_profile
from tools.local_runtime import serve

ORIGIN = os.environ.get("ABP_PLATFORM_ORIGIN", "https://platform:19444")


def configure_logging() -> None:
    """Platform warnings (sanitized codes, class names) go to stderr, so `docker logs` shows them."""
    logging.basicConfig(
        level=logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        stream=sys.stderr,
    )
    logging.getLogger("agent_platform_api").setLevel(logging.INFO)


def main(argv: list[str] | None = None) -> int:
    configure_logging()
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("candidate", "worker"))
    parser.add_argument(
        "--profile", type=Path, default=Path("/run/abp/runtime-profile.json")
    )
    arguments = parser.parse_args(sys.argv[1:] if argv is None else argv)
    secrets_dir = arguments.profile.parent
    api_secret = secrets_dir / "api-client-secret"
    if (
        "KEYCLOAK_INTROSPECTION_CLIENT_SECRET" not in os.environ
        and api_secret.is_file()
    ):
        os.environ["KEYCLOAK_INTROSPECTION_CLIENT_SECRET"] = (
            api_secret.read_text().strip()
        )
    serve.configure(runtime_profile.load(arguments.profile))
    serve.WORKER_ENTRY = Path(__file__).resolve()
    profile = serve.PROFILE
    build_info = {"commit": os.environ.get("ABP_IMPLEMENTATION_COMMIT", "container")}
    state = serve.install_composition(arguments.mode, build_info)
    del state
    from agent_platform_api import local_credential_server
    from agent_platform_api.model_credentials.key_file import MasterKeyFile

    key_file = profile.file("launch.credential_master_key_file")
    MasterKeyFile(key_file).read()
    kwargs: dict[str, object] = {
        "model_credential_reveal_enabled": True,
        "notification_runtime_enabled": True,
        "credential_master_key_file": key_file,
        "model_usage_approvals": True,
    }
    # `local_credential_server.configured_server` is the factory installed by install_composition.
    server = local_credential_server.configured_server(
        ORIGIN,
        str(profile.file("launch.certificate")),
        str(profile.file("launch.private_key")),
        **kwargs,
    )
    server.run()
    return 0 if server.started else 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:  # noqa: BLE001 -- finite diagnostic only
        print(json.dumps({"status": "FAIL", "error_class": type(error).__name__}))
        raise SystemExit(2) from None
