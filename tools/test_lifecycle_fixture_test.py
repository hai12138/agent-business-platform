"""Isolation gates: real execution must never inherit operational targets or credentials."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tools.test_lifecycle_fixture import (
    DB_IMAGE,
    GATEWAY_LOCK,
    SyntheticWorkflow,
    closed_environment,
    fresh_name,
    verify_gateway,
)
from tools.test_lifecycle_http_smoke import run


@pytest.mark.parametrize(
    "name",
    [
        "PGHOST",
        "PLATFORM_DATABASE_URL",
        "KEYCLOAK_ISSUER",
        "S1_TEST_DATABASE_URL",
        "DSH_GATEWAY_CONTEXT_KEY",
        "MODEL_API_KEY",
        "SSLKEYLOGFILE",
    ],
)
def test_inherited_operational_configuration_rejected(monkeypatch, name):
    monkeypatch.setenv(name, "synthetic-rejection-probe")
    with pytest.raises(ValueError, match="fixture_requires_clean_environment"):
        closed_environment()


def test_fixture_names_are_unique_and_storage_image_is_pinned():
    assert fresh_name("db") != fresh_name("db")
    assert fresh_name("db").startswith("agent-test-lifecycle-db-")
    assert "@sha256:" in DB_IMAGE
    assert "@sha256:" in json.loads(GATEWAY_LOCK.read_text())["bundle_image"]


def test_unverified_gateway_does_not_become_test_evidence(tmp_path: Path):
    (tmp_path / "contents.sha256.json").write_text("{}")
    with pytest.raises(ValueError, match="gateway_manifest_mismatch"):
        verify_gateway(tmp_path)


@pytest.mark.parametrize(
    "origin",
    [
        "https://example.test",
        "http://localhost:18141",
        "http://127.0.0.1:18141/path",
        "http://user@127.0.0.1:18141",
    ],
)
def test_smoke_refuses_non_fixture_target(origin):
    with pytest.raises(ValueError, match="isolated_loopback_fixture_required"):
        run(origin)


def test_synthetic_workflow_retains_distinct_external_processes():
    engine = SyntheticWorkflow("synthetic-process-definition")
    first = engine.start("definition-1", "business-1", "trace")
    second = engine.start("definition-1", "business-2", "trace")
    assert first.records[0].id != second.records[0].id
    assert engine.find_instances("definition-1", "business-1", "trace") == first
    assert engine.find_instances("definition-1", "business-2", "trace") == second
    assert engine.find_instances("definition-2", "business-1", "trace").records == ()
