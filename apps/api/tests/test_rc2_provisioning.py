"""Synthetic public-wire responses only; no actual engine/credential/qualification."""

import json
from dataclasses import asdict, replace
from typing import Any
from uuid import uuid4

import pytest
from pydantic import SecretStr

from agent_platform_api.content.configuration import ExactConfigurationReference
from agent_platform_api.knowledge_engine.domain import KnowledgeEngineError
from agent_platform_api.knowledge_engine.rc2_codec import Rc2WireResponse
from agent_platform_api.knowledge_engine.rc2_provisioning import (
    PROVIDER,
    ProvisioningPlan,
    ProvisioningRequest,
    Rc2ProvisioningAdapter,
)

TOKEN = ("synthetic_workload_only_" + "a" * 43)[:43]


def response(data: object) -> Rc2WireResponse:
    return Rc2WireResponse(
        200, json.dumps({"code": 0, "data": data, "message": "success"}).encode()
    )


class Authority:
    def __init__(self) -> None:
        self.reserved = False
        self.revoked = False
        self.checks = 0

    def current(self, plan: ProvisioningPlan, qualification: ExactConfigurationReference) -> None:
        self.checks += 1
        if self.revoked:
            raise KnowledgeEngineError("revoked")

    def reserve_create(
        self, plan: ProvisioningPlan, qualification: ExactConfigurationReference
    ) -> None:
        if self.reserved:
            raise KnowledgeEngineError("already_attempted")
        self.reserved = True

    def require_attempt(
        self, plan: ProvisioningPlan, qualification: ExactConfigurationReference
    ) -> None:
        self.current(plan, qualification)
        if not self.reserved:
            raise KnowledgeEngineError("no_create_attempt")


class Wire:
    def __init__(self, plan: ProvisioningPlan, authority: Authority) -> None:
        self.plan, self.authority = plan, authority
        self.requests: list[ProvisioningRequest] = []
        self.detail: dict[str, Any] = {
            "id": "instance",
            "instance_name": plan.instance_name,
            "provider_id": plan.provider_id,
            "region": "",
            "base_url": plan.broker_endpoint,
            "api_key": TOKEN,
            "status": "active",
        }
        self.model: dict[str, Any] = {
            "name": plan.wire_model,
            "model_type": ["embedding"],
            "max_tokens": plan.max_tokens,
            "status": "active",
            "verify": "unknown",
            "features": [],
            "extra": {"max_tokens": plan.max_tokens},
        }
        self.tenant: dict[str, Any] = {
            "model_id": "tenant-model",
            "tenant_id": plan.tenant_id,
            "tenant_name": "owned",
            "model_type": ["embedding"],
            "name": plan.wire_model,
            "provider_id": plan.provider_id,
            "provider_name": PROVIDER,
            "instance_id": "instance",
            "instance_name": plan.instance_name,
            "rank": 500,
        }
        self.fail_post = False
        self.revoke_detail = False
        self.duplicate = False
        self.existing = False

    def send(
        self, request: ProvisioningRequest, qualification: ExactConfigurationReference
    ) -> Rc2WireResponse:
        self.requests.append(request)
        if request.method == "POST":
            assert self.authority.reserved
            if self.fail_post:
                raise TimeoutError(TOKEN)
            return response(None)
        if request.path.endswith("/instances"):
            return response(
                [
                    {
                        "id": "existing",
                        "instance_name": self.plan.instance_name,
                        "provider_id": self.plan.provider_id,
                        "region": "",
                        "status": "active",
                    }
                ]
                if self.existing
                else []
            )
        if request.path.endswith("?type=embedding"):
            return response([self.tenant, self.tenant] if self.duplicate else [self.tenant])
        if request.path.endswith("/models"):
            return response([self.model])
        if self.revoke_detail:
            self.authority.revoked = True
        return response(self.detail)


def fixture() -> tuple[
    ProvisioningPlan, ExactConfigurationReference, Authority, Wire, Rc2ProvisioningAdapter
]:
    assert len(TOKEN) == 43
    plan = ProvisioningPlan(
        uuid4(), "tenant", "provider", "wire-embed", "https://localhost:19450/v1", 8192
    )
    ref = ExactConfigurationReference(id=uuid4(), revision=1, sha256="a" * 64)
    authority = Authority()
    wire = Wire(plan, authority)
    return plan, ref, authority, wire, Rc2ProvisioningAdapter(wire, authority)


def test_explicit_single_embedding_and_safe_mapping_no_discovery_or_secret_evidence() -> None:
    plan, ref, authority, wire, adapter = fixture()
    result = adapter.create(plan, SecretStr(TOKEN), ref)
    assert result.dataset_tenant_model_ref == "tenant-model"
    assert result.provider_instance_id == "instance" and result.wire_model == "wire-embed"
    assert len(wire.requests) == 5 and sum(r.method == "POST" for r in wire.requests) == 1
    assert all("connection" not in r.path and "balance" not in r.path for r in wire.requests)
    body = json.loads(wire.requests[1].body)
    assert body == {
        "instance_name": plan.instance_name,
        "api_key": TOKEN,
        "base_url": plan.broker_endpoint,
        "region": "",
        "model_info": [
            {
                "model_name": "wire-embed",
                "model_type": ["embedding"],
                "max_tokens": 8192,
                "extra": {},
            }
        ],
    }
    assert TOKEN not in repr(result) + repr(wire.requests) + json.dumps(asdict(result), default=str)
    assert not hasattr(wire.requests[1], "digest")
    assert not hasattr(result, "qualification") and authority.checks >= 10


def test_missing_qualification_or_authority_zero_requests() -> None:
    plan, ref, _, wire, adapter = fixture()
    with pytest.raises(KnowledgeEngineError, match="unqualified"):
        adapter.create(plan, SecretStr(TOKEN))
    with pytest.raises(KnowledgeEngineError, match="unqualified"):
        Rc2ProvisioningAdapter(wire).create(plan, SecretStr(TOKEN), ref)
    assert wire.requests == []


def test_unknown_create_never_resends_and_explicit_readback_can_recover() -> None:
    plan, ref, _, wire, adapter = fixture()
    wire.fail_post = True
    with pytest.raises(KnowledgeEngineError, match="unknown") as error:
        adapter.create(plan, SecretStr(TOKEN), ref)
    assert TOKEN not in str(error.value) and error.value.__suppress_context__
    with pytest.raises(KnowledgeEngineError, match="already_attempted"):
        adapter.create(plan, SecretStr(TOKEN), ref)
    assert sum(r.method == "POST" for r in wire.requests) == 1
    assert adapter.readback(plan, SecretStr(TOKEN), ref).dataset_tenant_model_ref == "tenant-model"


@pytest.mark.parametrize(
    "field,value",
    [
        ("base_url", "https://other/v1"),
        ("api_key", "other"),
        ("provider_id", "other"),
        ("instance_name", "old"),
        ("status", "inactive"),
        ("extra", "unexpected"),
    ],
)
def test_detail_mismatch_closed_before_model_read(field: str, value: object) -> None:
    plan, ref, _, wire, adapter = fixture()
    wire.authority.reserved = True
    wire.detail[field] = value
    with pytest.raises(KnowledgeEngineError):
        adapter.readback(plan, SecretStr(TOKEN), ref)
    assert len(wire.requests) == 1


@pytest.mark.parametrize(
    "field,value",
    [
        ("name", "other"),
        ("features", ["is_tools"]),
        ("extra", {"max_tokens": 8192, "batch_size": 1}),
        ("model_type", ["embedding", "chat"]),
        ("max_tokens", 8192.0),
    ],
)
def test_model_configuration_changes_are_not_silently_accepted(field: str, value: object) -> None:
    plan, ref, _, wire, adapter = fixture()
    wire.authority.reserved = True
    wire.model[field] = value
    with pytest.raises(KnowledgeEngineError):
        adapter.readback(plan, SecretStr(TOKEN), ref)


@pytest.mark.parametrize(
    "field,value",
    [
        ("provider_name", "vllm"),
        ("tenant_id", "foreign"),
        ("name", "other"),
        ("model_type", ["chat"]),
        ("model_id", TOKEN),
        ("extra", True),
    ],
)
def test_tenant_mapping_is_exact_and_never_retains_secret_echo(field: str, value: object) -> None:
    plan, ref, _, wire, adapter = fixture()
    wire.authority.reserved = True
    wire.tenant[field] = value
    with pytest.raises(KnowledgeEngineError):
        adapter.readback(plan, SecretStr(TOKEN), ref)


def test_existing_instance_ambiguity_and_revocation_stop() -> None:
    plan, ref, _, wire, adapter = fixture()
    wire.existing = True
    with pytest.raises(KnowledgeEngineError, match="not_fresh"):
        adapter.create(plan, SecretStr(TOKEN), ref)
    assert len(wire.requests) == 1
    wire.authority.reserved = True
    wire.duplicate = True
    with pytest.raises(KnowledgeEngineError, match="ambiguous"):
        adapter.readback(plan, SecretStr(TOKEN), ref)
    wire.revoke_detail = True
    with pytest.raises(KnowledgeEngineError, match="revoked"):
        adapter.readback(plan, SecretStr(TOKEN), ref)


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://localhost:1234/v1",
        "https://localhost:0/v1",
        "https://localhost:19450/v1/",
        "https://localhost:19450/v1?x=1",
        "https://localhost:19450/other",
    ],
)
def test_endpoint_escape_zero_requests(endpoint: str) -> None:
    plan, ref, _, wire, adapter = fixture()
    with pytest.raises(KnowledgeEngineError):
        adapter.create(replace(plan, broker_endpoint=endpoint), SecretStr(TOKEN), ref)
    assert wire.requests == []


@pytest.mark.parametrize("token", ["", "a" * 42, "a" * 44, "a" * 42 + "+", "a" * 42 + " "])
def test_wrong_workload_credential_format_zero_io(token: str) -> None:
    plan, ref, _, wire, adapter = fixture()
    with pytest.raises(KnowledgeEngineError, match="credential_denied"):
        adapter.create(plan, SecretStr(token), ref)
    assert wire.requests == []


def test_no_secret_bearing_readback_for_never_attempted_or_existing_instance() -> None:
    plan, ref, _, wire, adapter = fixture()
    with pytest.raises(KnowledgeEngineError, match="no_create_attempt"):
        adapter.readback(plan, SecretStr(TOKEN), ref)
    assert wire.requests == []
    wire.existing = True
    with pytest.raises(KnowledgeEngineError, match="not_fresh"):
        adapter.create(plan, SecretStr(TOKEN), ref)
    with pytest.raises(KnowledgeEngineError, match="no_create_attempt"):
        adapter.readback(plan, SecretStr(TOKEN), ref)
    assert len(wire.requests) == 1 and wire.requests[0].path.endswith("/instances")
