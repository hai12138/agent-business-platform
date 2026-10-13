"""Run the platform/DSH service composition offline, never a server or database.

Invoke with the existing deny-network.sb via sandbox-exec and an empty environment.
All executable/artifact locations are explicit arguments, not discovered credentials.
"""

import argparse
import ctypes
import hashlib
import os
import sys
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("node", type=Path)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("bundle_sha256")
    parser.add_argument("--integration-only", action="store_true")
    parser.add_argument("--case", default="")
    args = parser.parse_args()
    if sys.platform != "darwin" or not all(
        item.is_absolute() for item in (args.root, args.node, args.bundle)
    ):
        print("offline_boundary_unavailable")
        return 1
    try:
        check = ctypes.CDLL("/usr/lib/libsandbox.1.dylib", use_errno=True).sandbox_check
        check.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int]
        check.restype = ctypes.c_int
        if any(
            check(os.getpid(), operation, 0) != 1
            for operation in (b"network-inbound", b"network-outbound", b"network-bind")
        ):
            raise ValueError("offline_boundary_unavailable")
        if hashlib.sha256(args.bundle.read_bytes()).hexdigest() != args.bundle_sha256:
            raise ValueError("offline_artifact_mismatch")
    except (OSError, ValueError, AttributeError):
        print("offline_boundary_or_artifact_unavailable")
        return 1

    root = args.root
    validation = root / "services/dsh-gateway/model-validation"
    sys.path[:0] = [str(root), str(root / "apps/api"), str(root / "apps/api/tests")]
    # A second explicit stop prevents a test from even attempting a DB connection.
    import psycopg
    import pytest

    def no_database(*_args: object, **_kwargs: object) -> None:
        raise AssertionError("database_access_forbidden_in_offline_integration")

    blocker = pytest.MonkeyPatch()
    blocker.setattr(psycopg, "connect", no_database)
    blocker.setattr(psycopg.Connection, "connect", no_database)
    blocker.setattr(psycopg.AsyncConnection, "connect", no_database)

    class Configuration:
        def pytest_configure(self, config: pytest.Config) -> None:
            config.__dict__["dsh_integration_tools"] = {
                "node": args.node,
                "runner": validation / "integration-runner.mjs",
                "bundle": args.bundle,
                "bundle_sha256": args.bundle_sha256,
                "python": Path(sys.executable),
            }

    names = ["test_dsh_model_integration.py"]
    if not args.integration_only:
        names += [
            "test_dsh_host_boundary.py",
            "test_dsh_composition.py",
            "test_dsh_host_integration.py",
            "test_dsh_callback_deadline.py",
            "test_security_maintenance_connection_cleanup.py",
            "test_dsh_offline_cleanup.py",
            "test_platform_development_access.py",
            "test_authorization_decision.py",
            "test_model_credentials.py",
            "test_model_credentials_authority.py",
            "test_deepseek_protocol.py",
            "test_provider_boundary.py",
            "test_provider_http.py",
            "test_provider_diagnostic_gaps.py",
            "test_provider_egress.py",
        ]
    print(
        "OS deny-network verified; database entry points blocked; synthetic transport only."
    )
    return int(
        pytest.main(
            [
                "-q",
                "-o",
                "addopts=",
                "--tb=short",
                "-p",
                "no:cacheprovider",
                "-k",
                args.case,
                "--junitxml",
                str(validation / ".cache/platform-integration.junit.xml"),
            ]
            + [str(root / "apps/api/tests" / name) for name in names],
            plugins=[Configuration()],
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
