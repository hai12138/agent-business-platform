"""Test-only fresh process readback of a live ownership-verified disposable database."""
import hashlib
import json
import os
import sys
from pathlib import Path
from uuid import UUID

from agent_platform_api import main
from agent_platform_api.business.version import snapshot_hash
from test_access_http import (
    AccessApplication,
    AuthorizationService,
    CasbinAuthorizationEngine,
    PostgresAccessRepository,
    PostgresPrincipalDirectory,
    SyntheticVerifier,
    access_request,
    bearer,
)

from tools.analyst_owned_postgres import load_owned_postgres

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (
    "apps/api/agent_platform_api/main.py",
    "apps/api/agent_platform_api/model_governance/modeling_catalog.py",
    "apps/api/agent_platform_api/capability/egress_modeling_catalog.py",
    "tools/catalog_owned_readback.py",
)


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def sources():
    assert Path(main.__file__).resolve() == ROOT / SOURCES[0], "wrong imported application"
    return {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in SOURCES}


def read_current(app, business_id):
    assert not hasattr(app.state, "provider_runtime"), "no provider transport is configured"
    base = "/v1/businesses/" + str(UUID(str(business_id)))
    rows = {}
    for suffix in ("", "/revisions", "/versions", "/dependencies", "/readiness",
                   "/resources/model", "/resources/data_egress_policy"):
        status, value = access_request(app, "GET", base + suffix, headers=bearer("reader-token"))
        assert status == 200, (suffix, status)
        rows[suffix] = value
    for frozen in rows["/versions"]:
        assert frozen["integrity_hash"] == snapshot_hash(frozen)
    return {"fingerprints": {key: digest(value) for key, value in rows.items()},
            "revision": rows[""]["revision"], "ready": rows["/readiness"]["test_ready"],
            "frozen_hashes": [row["integrity_hash"] for row in rows["/versions"]]}


def main_readback(proof, business_id):
    target = load_owned_postgres(Path(proof))
    dsn = target.dsn
    access = AccessApplication(PostgresAccessRepository(dsn), PostgresPrincipalDirectory(dsn),
                               SyntheticVerifier(), AuthorizationService(CasbinAuthorizationEngine()))
    os.environ["PLATFORM_DATABASE_URL"] = dsn
    try:
        app = main.create_app(access_application=access)
    finally:
        del os.environ["PLATFORM_DATABASE_URL"]
    result = read_current(app, business_id)
    target.verify()
    return {"pid": os.getpid(), "sources": sources(), "state": result,
            "provider_runtime_configured": False}


if __name__ == "__main__":
    print(json.dumps(main_readback(*sys.argv[1:]), sort_keys=True))
