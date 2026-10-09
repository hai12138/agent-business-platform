"""Start the dedicated Vite profile with a closed environment before Node imports Vite."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from .launch import ROOT, SafeParser
from .tls_paths import validate_tls_paths


def web_environment(
    certificate: Path, private_key: Path, ca_file: Path, source: dict[str, str]
) -> dict[str, str]:
    cert, key = validate_tls_paths(certificate, private_key)
    paths = [cert, key, ca_file.resolve(strict=True)]
    if any(not path.is_file() for path in paths) or len(set(paths)) != 3:
        raise ValueError("explicit_distinct_local_tls_files_required")
    # No DEBUG, NODE_OPTIONS, proxy, VITE_*, TLS bypass/keylog or loader inheritance.
    clean: dict[str, str] = {
        key: source[key] for key in ("PATH", "HOME", "LANG", "TMPDIR") if key in source
    }
    clean.update(
        LOCAL_ACCEPTANCE_LAUNCH_MODE="strict",
        LOCAL_ACCEPTANCE_CERTIFICATE=str(paths[0]),
        LOCAL_ACCEPTANCE_PRIVATE_KEY=str(paths[1]),
        NODE_EXTRA_CA_CERTS=str(paths[2]),
    )
    return clean


def main(argv: list[str] | None = None) -> int:
    try:
        parser = SafeParser(description=__doc__)
        parser.add_argument("--certificate", type=Path, required=True)
        parser.add_argument("--private-key", type=Path, required=True)
        parser.add_argument("--ca-file", type=Path, required=True)
        args = parser.parse_args(argv)
        environment = web_environment(
            args.certificate, args.private_key, args.ca_file, dict(os.environ)
        )
        return subprocess.run(
            [
                "node",
                str(ROOT / "apps/web/node_modules/vite/bin/vite.js"),
                "--config",
                str(ROOT / "apps/web/vite.local-acceptance.config.mjs"),
            ],
            cwd=ROOT / "apps/web",
            env=environment,
            check=False,
        ).returncode
    except Exception:  # noqa: BLE001 -- never expose private TLS paths/diagnostics
        print("local_acceptance_web_unavailable")
        return 2
