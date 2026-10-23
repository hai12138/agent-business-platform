"""Actual PG restart and new Python composition, no operational database or provider."""
import json
import os
import subprocess
import sys

import psycopg
import pytest
from modeling_catalog_pg_fixtures import catalog_pg
from test_modeling_catalog_http import bind_all
from test_modeling_catalog_owned_postgres import setup_business
from tools.analyst_owned_postgres import write_owned_postgres
from tools.catalog_owned_readback import ROOT, read_current, sources

pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.environ.get("K01_OWNED_POSTGRES") != "1", reason="explicit owned PG opt-in required")]


def started(dsn):
    with psycopg.connect(dsn) as connection:
        return connection.execute("SELECT pg_postmaster_start_time()::text").fetchone()[0]


def test_owned_database_and_process_restart_preserve_exact_bindings(monkeypatch, tmp_path):
    with catalog_pg(monkeypatch) as case:
        case.model()
        policy = case.policy()
        base, business = setup_business(case, policy)
        business = bind_all(case, base, business)
        status, frozen = case.request("POST", base + "/versions", {"expected_revision": 4})
        assert status == 201, frozen
        tmp_path.chmod(0o700)
        proof = tmp_path / "owned-target.json"
        write_owned_postgres(proof, case.target)
        env = {key: os.environ[key] for key in ("PATH", "HOME", "LANG", "TMPDIR")
               if key in os.environ}
        env["PYTHONPATH"] = os.pathsep.join(str(ROOT / name)
            for name in ("apps/api", "apps/api/tests", "services/workflow-adapter", "."))
        processes = set()

        def fresh():
            result = subprocess.run([sys.executable, "-B", "-m", "tools.catalog_owned_readback",
                str(proof), business["id"]], cwd=ROOT, env=env, capture_output=True,
                text=True, timeout=45, check=False)
            assert result.returncode == 0, result.stderr
            value = json.loads(result.stdout)
            assert value["pid"] != os.getpid() and value["pid"] not in processes
            processes.add(value["pid"])
            assert value["sources"] == sources()
            assert value["provider_runtime_configured"] is False
            assert value["state"] == read_current(case.app, business["id"])
            return value["state"]

        before = fresh()
        assert before["ready"] is True and before["revision"] == 4
        assert before["frozen_hashes"] == [frozen["integrity_hash"]]
        previous = started(case.dsn)
        case.target.restart()
        assert started(case.dsn) != previous
        assert fresh() == before
        case.grant(p for p in case.rules
                   if not (p.resource_type == "data_egress_policy" and p.action == "read"))
        revoked = fresh()
        assert revoked["ready"] is False
        for key in ("", "/revisions", "/versions", "/dependencies", "/resources/model"):
            assert revoked["fingerprints"][key] == before["fingerprints"][key]
        assert revoked["frozen_hashes"] == before["frozen_hashes"]
        assert revoked["fingerprints"]["/resources/data_egress_policy"] != before[
            "fingerprints"]["/resources/data_egress_policy"]
        assert len(processes) == 3
