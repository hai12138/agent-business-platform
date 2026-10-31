"""Concrete reviewed operator and durable provisioning ledger, isolated PG only."""

from dataclasses import replace
from uuid import uuid4

import psycopg
import pytest
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_admission_postgres import admission as admission
from test_content_configuration_postgres import configured as configured
from test_content_http import scenario as scenario
from test_content_live_rc2_postgres import live as live
from test_content_provider_workload_issuer_postgres import Prepared
from test_content_provider_workload_issuer_postgres import prepared as prepared

from agent_platform_api.content_provider.domain import BrokerError, sha
from agent_platform_api.content_provider.g_domain import QualificationReceipt, WorkloadIncarnation
from agent_platform_api.content_provider.g_operator import ReviewedOperatorImport, plan_digest
from agent_platform_api.knowledge_engine.rc2_provisioning import ProvisionedModel, ProvisioningPlan

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


def operator(prepared: Prepared):
    repository = prepared.issuer.repository
    inc = repository.exact(WorkloadIncarnation, prepared.binding.incarnation)
    plan = ProvisioningPlan(
        inc.id,
        "synthetic-tenant",
        "OpenAI-API-Compatible",
        prepared.binding.wire_model,
        inc.broker_endpoint,
        2048,
    )
    authority = ReviewedOperatorImport(
        repository,
        prepared.live.actor,
        uuid4(),
        approved_digests=frozenset({plan_digest(plan), prepared.binding.reference().sha256}),
    )
    return authority, plan, inc


def attempt_count(prepared: Prepared) -> int:
    with psycopg.connect(prepared.issuer.repository.dsn) as c:
        row = c.execute(
            "SELECT count(*) FROM platform_content_provider.g_provision_attempt"
        ).fetchone()
        assert row is not None
        return int(row[0])


def test_operator_default_deny_does_not_reserve_or_read_secret_bearing_instance(prepared: Prepared):
    _, plan, inc = operator(prepared)
    denied = ReviewedOperatorImport(prepared.issuer.repository, prepared.live.actor, uuid4())
    for action in (denied.current, denied.reserve_create, denied.require_attempt):
        with pytest.raises(BrokerError):
            action(plan, inc.qualification)
    assert attempt_count(prepared) == 0


def test_import_requires_reviewed_exact_artifact_bytes_and_does_not_create_authority(
    prepared: Prepared,
):
    authority, _, inc = operator(prepared)
    raw = b"synthetic measured artifact; no engine was run"
    receipt = authority.repository.exact(QualificationReceipt, inc.qualification).model_copy(
        update={
            "id": uuid4(),
            "artifact_digests": (sha(raw),),
            "reviewer_id": prepared.live.actor.id,
        }
    )
    approved = ReviewedOperatorImport(
        authority.repository,
        prepared.live.actor,
        uuid4(),
        approved_digests=frozenset({receipt.reference().sha256}),
    )
    with pytest.raises(BrokerError):
        approved.retain(receipt, artifacts={sha(raw): b"changed artifact"})
    with pytest.raises(BrokerError):
        approved.repository.read(QualificationReceipt, receipt.id)
    assert approved.retain(receipt, artifacts={sha(raw): raw}) == receipt.reference()
    assert approved.retain(receipt, artifacts={sha(raw): raw}) == receipt.reference()
    assert attempt_count(prepared) == 0


def test_one_durable_create_unknown_can_only_readback_same_plan_after_restart(prepared: Prepared):
    authority, plan, inc = operator(prepared)
    authority.current(plan, inc.qualification)
    with pytest.raises(BrokerError):
        authority.require_attempt(plan, inc.qualification)
    authority.reserve_create(plan, inc.qualification)
    restarted = ReviewedOperatorImport(
        authority.repository, prepared.live.actor, uuid4(), approved_digests=authority.approved
    )
    restarted.require_attempt(plan, inc.qualification)
    with pytest.raises(BrokerError, match="content_provider_conflict"):
        restarted.reserve_create(plan, inc.qualification)
    changed = replace(plan, max_tokens=4096)
    separately_approved = ReviewedOperatorImport(
        authority.repository,
        prepared.live.actor,
        uuid4(),
        approved_digests=authority.approved | {plan_digest(changed)},
    )
    with pytest.raises(BrokerError):
        separately_approved.require_attempt(changed, inc.qualification)
    assert attempt_count(prepared) == 1


def test_provision_attempt_cannot_be_nested_in_uncommitted_parent(prepared: Prepared):
    authority, plan, inc = operator(prepared)
    with (
        authority.repository.transaction(),
        pytest.raises(RuntimeError, match="standalone transaction boundary"),
    ):
        authority.reserve_create(plan, inc.qualification)
    assert attempt_count(prepared) == 0


def test_binding_requires_actual_attempt_and_exact_readback_mapping(prepared: Prepared):
    authority, plan, inc = operator(prepared)
    result = ProvisionedModel(
        inc.id,
        plan.tenant_id,
        plan.provider_id,
        prepared.binding.provider_instance,
        plan.instance_name,
        prepared.binding.dataset_tenant_model_ref,
        plan.wire_model,
        plan.broker_endpoint,
        plan.max_tokens,
    )
    with pytest.raises(BrokerError):
        authority.retain_binding(plan, result, prepared.binding)
    authority.reserve_create(plan, inc.qualification)
    with pytest.raises(BrokerError):
        authority.retain_binding(
            plan, replace(result, dataset_tenant_model_ref="foreign"), prepared.binding
        )
    assert authority.retain_binding(plan, result, prepared.binding) == prepared.binding.reference()
    assert attempt_count(prepared) == 1
