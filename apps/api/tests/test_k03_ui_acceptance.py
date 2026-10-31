"""Opt-in real K03 HTTP, owned PG/Flowable and actual production-App browser evidence."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
from dataclasses import replace
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest
from tools.analyst_owned_postgres import closed_environment
from tools.local_acceptance.k03_ui import K03Fixture, owned_k03

from agent_platform_api.authorization.domain import DecisionEffect

ROOT = Path(__file__).resolve().parents[3]
pytestmark = [pytest.mark.integration, pytest.mark.skipif(
    os.environ.get("K03_OWNED_INTEGRATION") != "1", reason="K03 owned integration opt-in required")]


def hint(f: K03Fixture, target: UUID | None, actor: str = "writer") -> str:
    body = {"resource_type": "workflow_deployment", "action": "deploy"}
    if target is not None:
        body["resource_id"] = str(target)
    status, value = f.request("/v1/access/decisions", method="POST", body=body, actor=actor)
    assert status == 200, value
    return str(value["decision"])


def deploy(f: K03Fixture, *, actor: str = "writer", other: bool = False) -> tuple[int, Any]:
    return f.request("/v1/workflow-deployments", method="POST", actor=actor, body={
        "business_id": str(f.other_business if other else f.business),
        "version_id": str(f.other_version if other else f.version),
        "environment": "TEST", "idempotency_key": str(uuid4()),
    })


def retain(request: pytest.FixtureRequest, properties: dict[str, Any], name: str) -> None:
    request.node.user_properties.append(("k03_owned_evidence", json.dumps(properties)))
    folder = os.environ.get("K03_EVIDENCE_DIR")
    if folder:
        path = Path(folder)
        assert path.is_absolute()
        path.mkdir(parents=True, exist_ok=True)
        with (path / (name + ".json")).open("x") as stream:
            json.dump(properties, stream, indent=2)


def test_k03_exact_deployment_authority_real_http_worker_and_flowable(
    request: pytest.FixtureRequest,
) -> None:
    properties: dict[str, Any] = {}
    try:
        with owned_k03(properties) as f:
            directory = f.app.state.access_application.directory
            test_facts = directory.resource("workflow_deployment", f.business, "TEST")
            assert test_facts.facts_complete and test_facts.owner is None
            prod_facts = directory.resource("workflow_deployment", f.business, "PROD")
            assert not prod_facts.facts_complete and prod_facts.owner is None
            assert hint(f, None) == "deny"
            assert hint(f, f.business) == "allow"
            assert hint(f, f.other_business) == "deny"
            assert hint(f, uuid4()) == "deny"
            assert hint(f, f.business, "reader") == "deny"
            assert hint(f, f.business, "admin") == "deny"
            assert deploy(f, other=True)[0] == 403
            assert deploy(f, actor="reader")[0] == 403
            assert deploy(f, actor="admin")[0] == 403
            status, receipt = deploy(f)
            assert status == 202, receipt
            assert receipt["business_id"] == str(f.business)
            assert receipt["version_id"] == str(f.version)
            assert receipt["actor_id"] == str(f.writer)
            deadline = time.monotonic() + 25
            while receipt["state"] in ("pending", "dispatching"):
                assert time.monotonic() < deadline
                status, receipt = f.request("/v1/runtime-commands/" + receipt["id"])
                assert status == 200
                time.sleep(0.05)
            assert receipt["state"] == "succeeded", receipt
            status, deployment = f.request("/v1/workflow-deployments/" + receipt["target_id"])
            assert status == 200 and deployment["definition_id"]
            assert deployment["engine_deployment_id"]
            assert deployment["version_id"] == str(f.version)
            engine = f.flowable.adapter()
            definitions = engine.definitions(deployment["engine_deployment_id"], str(uuid4()))
            assert definitions.error is None, definitions
            assert definitions.total == 1 and len(definitions.records) == 1
            actual = definitions.records[0]
            assert (actual.id, actual.deployment_id) == (
                deployment["definition_id"], deployment["engine_deployment_id"],
            )
            deployed = engine.deployment(deployment["engine_deployment_id"], str(uuid4()))
            assert deployed.error is None, deployed
            assert len(deployed.records) == 1
            assert deployed.records[0].id == deployment["engine_deployment_id"]
            properties["flowable_public_rest_definition"] = [actual.id, actual.deployment_id]
            assert hint(f, UUID(receipt["target_id"])) == "deny"
            assert f.request("/v1/runtime-commands/" + receipt["id"], actor="reader")[0] == 403
            grant = next(p for p in f.grants if p.resource_type == "workflow_deployment")
            f.replace_grants((*f.grants, replace(grant, id=uuid4(), effect=DecisionEffect.DENY)))
            assert hint(f, f.business) == "deny" and deploy(f)[0] == 403
            f.replace_grants(tuple(p for p in f.grants if p.resource_type != "workflow_deployment"))
            assert hint(f, f.business) == "deny" and deploy(f)[0] == 403
            assert f.request("/v1/runtime-commands/" + receipt["id"])[0] == 403
            properties["checks"] = ["exact selector", "no global deployment authority",
                "foreign/missing selector deny", "read/freeze are insufficient",
                "bounded access administrator lacks deployment/installation_admin grant",
                "current explicit deny", "revocation",
                "real worker deployed to isolated Flowable", "current owner-only receipt read"]
            properties["receipt"] = receipt
            properties["deployment"] = deployment
    finally:
        retain(request, properties, "api-acceptance")


def test_k03_production_app_browser_real_api_and_database(
    request: pytest.FixtureRequest,
) -> None:
    properties: dict[str, Any] = {}
    try:
        with owned_k03(properties) as f:
            environment = closed_environment()
            for key in ("PLAYWRIGHT_MODULE", "CHROME_EXECUTABLE", "K03_EVIDENCE_DIR"):
                assert os.environ.get(key), key + " is required; browser never downloads tools"
                environment[key] = os.environ[key]
            environment.update(K03_API_BASE=f.base, K03_OWNER=f.owner)
            node = shutil.which("node")
            assert node is not None
            result = subprocess.run([node, "tools/frontend-k03-browser.mjs"], cwd=ROOT,
                env=environment, capture_output=True, text=True, timeout=300, check=False)
            properties["browser_exit"] = result.returncode
            properties["browser_stdout"] = result.stdout
            properties["browser_stderr"] = result.stderr
            assert result.returncode == 0, result.stdout + result.stderr
            status, policies = f.request(f"/v1/access/role-policies/business/{f.role}")
            assert status == 200
            properties["saved_policy_version"] = policies["policy_version"]
            properties["saved_rule_count"] = len(policies["policies"])
            assert len(policies["policies"]) == 3
            assert {(p["action"], tuple(p["resource_ids"])) for p in policies["policies"]} == {
                ("query", (str(f.capability),)), ("query", (str(f.rival_capability),)),
                ("action", (str(f.action_capability),)),
            }
            for policy in policies["policies"]:
                assert policy["resource_type"] == "business_capability"
                assert policy["scope"] == "explicit_resources"
                assert policy["effect"] == "allow" and policy["environment"] == "TEST"
                assert policy["business_id"] == str(f.business)
                assert policy["business_version_id"] == str(f.version)
            properties["saved_policies"] = policies["policies"]
    finally:
        retain(request, properties, "browser-acceptance")
