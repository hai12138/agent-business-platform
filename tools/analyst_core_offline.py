"""Offline Analyst core driver: explicit DSH artifact and disposable PostgreSQL only.

Run under a host OS sandbox allowing only the verified disposable database port. The DSH
child independently requires its existing deny-network sandbox. Restart is done
by the outer test controller, never by this process or production application.
"""

from __future__ import annotations

import argparse
import errno
import hashlib
import json
import os
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, cast


def owned_database_dsn() -> str | None:
    proof = os.environ.get("ANALYST_CORE_OWNED_PROOF")
    if proof is None:
        return None
    from psycopg.conninfo import make_conninfo

    from tools.analyst_owned_postgres import USER, read_owned_metadata

    if any(key.upper().startswith("PG") for key in os.environ):
        raise ValueError("owned target forbids database environment overrides")
    metadata = read_owned_metadata(Path(proof))
    dsn = make_conninfo(host="127.0.0.1", hostaddr="127.0.0.1", port=str(metadata["port"]),
                       user=USER, dbname=USER, password="synthetic-test-only")
    if os.environ.get("S1_TEST_DATABASE_URL") != dsn:
        raise ValueError("owned database selection mismatch")
    return dsn


def boundary(owned: bool = False) -> None:
    if sys.platform != "darwin":
        raise ValueError("this offline driver is qualified only on Darwin")
    # Verify deny behavior for provider destinations AND adjacent local databases.
    targets = [("192.0.2.1", 443), ("127.0.0.1", 55434)]
    for target in targets + ([("127.0.0.1", 55432), ("127.0.0.1", 55433)] if owned else []):
        with socket.socket() as channel:
            channel.settimeout(0.1)
            if channel.connect_ex(target) != errno.EPERM:
                raise ValueError("required external/live-database denial is absent")


def readback(expectation: Path) -> int:
    # No workers, runtime, credentials or transport are constructed in this process.
    import psycopg
    from agent_platform_api.analyst.application import AnalystApplication
    from agent_platform_api.authorization.application import AccessApplication
    from agent_platform_api.authorization.casbin_adapter import (
        CasbinAuthorizationEngine,
    )
    from agent_platform_api.authorization.service import AuthorizationService
    from agent_platform_api.business.application import ModelingApplication
    from agent_platform_api.business.service import ModelingService
    from agent_platform_api.business.version import snapshot_hash
    from agent_platform_api.identity.service import IdentityService
    from agent_platform_api.main import create_app
    from agent_platform_api.organization.service import OrganizationService
    from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
    from agent_platform_api.persistence.access_repository import (
        PostgresAccessRepository,
    )
    from agent_platform_api.persistence.analyst_repository import (
        PostgresAnalystRepository,
    )
    from agent_platform_api.persistence.business_repository import (
        PostgresBusinessRepository,
    )
    from agent_platform_api.persistence.identity_repository import (
        PostgresIdentityRepository,
    )
    from agent_platform_api.persistence.organization_repository import (
        PostgresOrganizationRepository,
    )
    from agent_platform_api.persistence.role_repository import (
        PostgresBusinessRoleRepository,
        PostgresPlatformRoleRepository,
    )
    from agent_platform_api.role.service import BusinessRoleService, PlatformRoleService
    from test_access_http import SyntheticVerifier, access_request, bearer
    from test_access_postgres import validated_test_dsn

    expected = json.loads(expectation.read_text())
    dsn = owned_database_dsn() or validated_test_dsn(os.environ["S1_TEST_DATABASE_URL"])
    access = AccessApplication(
        PostgresAccessRepository(dsn),
        PostgresPrincipalDirectory(dsn),
        SyntheticVerifier(),
        AuthorizationService(CasbinAuthorizationEngine()),
    )
    app = create_app(
        IdentityService(PostgresIdentityRepository(dsn)),
        OrganizationService(PostgresOrganizationRepository(dsn)),
        PlatformRoleService(PostgresPlatformRoleRepository(dsn)),
        BusinessRoleService(PostgresBusinessRoleRepository(dsn)),
        access_application=access,
    )
    modeling = ModelingService(PostgresBusinessRepository(dsn))
    analyst = AnalystApplication(
        ModelingApplication(access, modeling), PostgresAnalystRepository(dsn)
    )
    app.state.modeling_service, app.state.analyst_application = modeling, analyst
    cid, tid, bid = (
        expected[key] for key in ("conversation_id", "turn_id", "business_id")
    )
    base = f"/v1/analyst-conversations/{cid}"
    results: dict[str, Any] = {}
    for key, path in {
        "draft": f"/v1/businesses/{bid}/draft",
        "conversation": base,
        "messages": base + "/messages",
        "turn": base + f"/turns/{tid}",
        "proposal": base + f"/turns/{tid}/proposal",
    }.items():
        status, value = access_request(app, "GET", path, None, bearer("reader-token"))
        assert status == 200, (key, status)
        results[key] = value
    assert snapshot_hash(results["draft"]) == expected["draft_hash"]
    assert (
        results["draft"]["revision"]
        == expected["confirmation"]["business_revision"]
        == 2
    )
    assert results["proposal"]["status"] == "confirmed"
    assert results["proposal"]["id"] == expected["confirmation"]["proposal_id"]
    assert len(results["messages"]) >= 4
    with psycopg.connect(dsn) as connection:
        database_started_at = cast(tuple[Any, ...], connection.execute(
            "SELECT pg_postmaster_start_time()::text"
        ).fetchone())[0]
        assert database_started_at != expected["database_started_at"]
        counts = {
            name: cast(tuple[Any, ...], connection.execute(
                f"SELECT count(*) FROM platform_provider_execution.{name}"
            ).fetchone())[0]
            for name in ("admission", "claim", "completion")
        }
    assert counts == expected["ledger_counts"]
    print(
        json.dumps(
            {
                "readback": "PASS",
                "process_id": os.getpid(),
                "draft_revision": 2,
                "draft_hash_equal": True,
                "proposal_status": "confirmed",
                "dispatch_increase": 0,
                "database_start_time_changed": True,
            }
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--readback", type=Path)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--node", type=Path)
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--bundle-sha256")
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--supervisor-control", type=Path)
    args = parser.parse_args()
    root = args.root or Path(__file__).resolve().parents[1]
    sys.path[:0] = [str(root), str(root / "apps/api"), str(root / "apps/api/tests")]
    owned_dsn = owned_database_dsn()
    boundary(owned_dsn is not None)
    if args.readback:
        return readback(args.readback)
    assert all(
        item and item.is_absolute()
        for item in (args.root, args.node, args.bundle, args.evidence)
    )
    assert hashlib.sha256(args.bundle.read_bytes()).hexdigest() == args.bundle_sha256
    assert not args.evidence.exists(), (
        "new evidence directory required for each attempt"
    )
    args.evidence.mkdir(parents=True)
    import pytest

    class Configuration:
        def pytest_configure(self, config: Any) -> None:
            config.dsh_integration_tools = {
                "node": args.node,
                "bundle": args.bundle,
                "bundle_sha256": args.bundle_sha256,
                "python": Path(sys.executable),
                "runner": root
                / "services/dsh-gateway/model-validation/integration-runner.mjs",
            }
            config.analyst_core_options = {"evidence": args.evidence, "root": root}
            if owned_dsn is not None:
                config.analyst_core_options["owned_dsn"] = owned_dsn

    original_popen = subprocess.Popen
    proxy = None
    extra_arguments: list[str] = []
    if args.supervisor_control:
        from tools.analyst_core_supervisor import ProxyFactory

        proxy = ProxyFactory(args.supervisor_control, original_popen)
        cast(Any, subprocess).Popen = proxy
        extra_arguments = ["--basetemp", str(args.supervisor_control / "pytest")]
    try:
        return int(
            pytest.main(
                [
                    "-q",
                    "-o",
                    "addopts=",
                    "--tb=short",
                    "-p",
                    "no:cacheprovider",
                    "--junitxml",
                    str(args.evidence / "postgres-core.junit.xml"),
                    str(root / "apps/api/tests/test_analyst_core_postgres.py"),
                ]
                + extra_arguments,
                plugins=[Configuration()],
            )
        )
    finally:
        cast(Any, subprocess).Popen = original_popen
        if proxy is not None:
            proxy.close()


if __name__ == "__main__":
    raise SystemExit(main())
