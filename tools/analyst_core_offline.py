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
from uuid import UUID


def owned_database_dsn() -> str | None:
    proof = os.environ.get("ANALYST_CORE_OWNED_PROOF")
    if proof is None:
        return None
    from psycopg.conninfo import make_conninfo

    from tools.analyst_owned_postgres import USER, read_owned_metadata

    if any(key.upper().startswith("PG") for key in os.environ):
        raise ValueError("owned target forbids database environment overrides")
    metadata = read_owned_metadata(Path(proof))
    dsn = make_conninfo(host="localhost", hostaddr="127.0.0.1", port=str(metadata["port"]),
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


def retained_snapshot(dsn: str, conversation_id: str, turn_ids: list[str]) -> dict[str, Any]:
    """Read complete synthetic evidence, validating each retained turn and its accounting."""
    import psycopg
    from agent_platform_api.analyst.domain import (
        ProviderAnalystTurn,
        parse_analyst_turn,
    )
    from agent_platform_api.analyst.execution_status import execution_status
    from agent_platform_api.business.version import snapshot_hash
    from agent_platform_api.persistence.analyst_repository import (
        PostgresAnalystRepository,
    )
    from agent_platform_api.provider_execution.repository import (
        ProviderExecutionRepository,
    )

    repository, ledger = PostgresAnalystRepository(dsn), ProviderExecutionRepository(dsn)
    turns, usage = {}, {}
    for identity in turn_ids:
        turn = repository.turn(UUID(conversation_id), UUID(identity))
        assert isinstance(turn, ProviderAnalystTurn) and turn.provider_result is not None
        result = turn.provider_result
        guidance = turn.job.context.modeling_guidance
        # Read retained evidence at its original version; never require the current writer.
        assert guidance is None or guidance.version in {
            "analyst-modeling-guidance/1", "analyst-modeling-guidance/2",
            "analyst-modeling-guidance/3", "analyst-modeling-guidance/4",
            "analyst-modeling-guidance/5", "analyst-modeling-guidance/6",
            "analyst-modeling-guidance/7",
        }
        admission = ledger.admission(turn.job.provider_admission_id)
        claim, receipt = ledger.claim(turn.job.id), ledger.completion(turn.job.id)
        assert admission is not None and claim is not None and receipt is not None
        assert (claim.source, claim.source_id, claim.admission_id) == (
            "analyst_job", turn.job.id, admission.id,
        )
        assert claim.owner_id == admission.owner_id == turn.owner_id
        assert claim.business_id == admission.business_id == turn.business_id
        assert claim.context_hash == admission.approved_context_hash == turn.job.context_hash
        assert claim.evidence_hash == snapshot_hash(
            admission.configuration.evidence.model_dump(mode="json")
        )
        assert receipt.claim_id == result.receipt.claim_id == result.job_id == turn.job.id
        assert receipt.output_hash == hashlib.sha256(result.output_canonical.encode()).hexdigest()
        # The actual host adapter retains its real_provider classification even
        # with synthetic sockets. The isolated driver proves zero supplier I/O.
        assert receipt.evidence_kind == result.receipt.evidence_kind == "real_provider"
        assert receipt.status == "passed"
        assert execution_status(turn, ledger).execution_state == "completed"
        turns[identity] = turn.model_dump(mode="json")
        usage[str(admission.id)] = list(ledger.usage(admission.id))
        assert usage[str(admission.id)] == [1, receipt.cost_minor_units]
    # The driver owns a fresh database: retain all rows, including canonical strings/digests.
    tables = [
        "platform_business." + name for name in (
            "analyst_conversations", "analyst_turns", "analyst_turn_revisions",
            "analyst_messages", "analyst_outbox", "analyst_confirmations", "revisions", "audit",
        )
    ] + ["platform_provider_execution." + name for name in (
        "admission", "claim", "completion", "outbox",
    )]
    with psycopg.connect(dsn) as connection:
        rows = {
            table: [row[0] for row in connection.execute(
                f"SELECT to_jsonb(r) FROM {table} r ORDER BY to_jsonb(r)::text"
            ).fetchall()] for table in tables
        }
    revisions = rows["platform_business.analyst_turn_revisions"]
    for identity in turn_ids:
        history = sorted((row for row in revisions if row["turn_id"] == identity),
                         key=lambda row: row["revision"])
        assert [row["revision"] for row in history] == [1, 2, 3]
        assert history[-1]["payload"] == turns[identity]
        for row in history:
            assert parse_analyst_turn(row["payload"]).model_dump(mode="json") == row["payload"]
    return {"turns": turns, "rows": rows, "usage": usage}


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
    retained = retained_snapshot(dsn, cid, expected["turn_ids"])
    assert retained == expected["retained"]
    for identity, turn in retained["turns"].items():
        status, value = access_request(
            app, "GET", base + f"/turns/{identity}", None, bearer("reader-token")
        )
        assert status == 200 and value == turn
    assert results["messages"] == expected["messages"]
    assert results["conversation"] == expected["conversation"]
    assert results["proposal"] == expected["proposal"]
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
                "retained_turns": len(retained["turns"]),
                "complete_history_and_accounting_equal": True,
                "retained_hash": snapshot_hash(retained),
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
