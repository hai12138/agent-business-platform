# ruff: noqa: E501, B039
"""CR-MODEL-SIMPLIFY-PATCH A: saving a model is its approval (fresh isolated PG)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from test_access_http import secured as secured  # noqa: F401
from test_access_postgres import database as database  # noqa: F401
from test_agent_assembly import agent_database as agent_database  # noqa: F401
from test_business_postgres import modeling_database as modeling_database  # noqa: F401
from test_business_publication import publication_database as publication_database  # noqa: F401
from test_model_approvals_postgres import (
    ApprovalScenario,
    credential,
    registry,
    scenario,  # noqa: F401
)
from test_runtime_postgres import runtime_database as runtime_database  # noqa: F401

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.model_approvals.domain import ModelPricing
from agent_platform_api.provider_execution.approval_reader import ModelApprovalReader

ROOT = Path(__file__).resolve().parents[3]
UP = (ROOT / "migrations/platform/0154_model_approval_free_prices.up.sql").read_text()
DOWN = (ROOT / "migrations/platform/0154_model_approval_free_prices.down.sql").read_text()
ADDRESS = ("93.184.216.34",)


def ensure(
    scenario: ApprovalScenario,  # noqa: F811
    registry_id: object,
    pricing: ModelPricing | None = None,
    who: Subject | None = None,
    token: str = "reader-token",
):
    with scenario.secured.access.authenticated(token):
        return scenario.approvals.ensure_saved(
            registry_id, who or scenario.manager, uuid4(), pricing
        )  # type: ignore[arg-type]


@pytest.fixture
def applied(scenario: ApprovalScenario, monkeypatch: pytest.MonkeyPatch) -> ApprovalScenario:  # noqa: F811
    with psycopg.connect(scenario.dsn, autocommit=True) as connection:
        connection.execute(UP)
    monkeypatch.setattr(
        scenario.approvals, "_resolved", lambda endpoint, location=None, plaintext=False: ADDRESS
    )
    return scenario


def test_a_saved_model_is_approved_with_zero_prices_all_purposes_and_no_expiry(
    applied: ApprovalScenario,
) -> None:
    row = registry(applied)
    credential(applied, row)
    item = ensure(applied, row.id)
    assert item is not None and item.status == "active" and item.revision == 1
    assert item.purposes == ("connection_test", "business_analysis", "agent")
    assert (item.currency, item.input_minor_units_per_million) == ("CNY", 0)
    assert item.output_minor_units_per_million == 0
    assert item.reason == "保存模型配置时自动批准" and item.approved_by == applied.manager.id
    assert item.allowed_addresses == ADDRESS
    assert item.valid_until is not None and item.valid_until > datetime.now(UTC) + timedelta(
        days=36000
    )
    assert (
        item.price_reference is not None
        and item.price_reference.version == f"r{item.registry_revision}"
    )
    policy = ModelApprovalReader(applied.dsn).read(row.id)
    assert policy is not None and policy.allow_agent and policy.allow_analyst
    assert policy.deepseek is not None and policy.deepseek.input_minor_units_per_million == 0
    assert policy.max_cost_minor_units == 500


def test_an_active_approval_is_not_repeated_and_a_modified_model_is_reapproved_with_the_same_prices(
    applied: ApprovalScenario,
) -> None:
    row = registry(applied)
    first = ensure(
        applied,
        row.id,
        ModelPricing(
            currency="USD", input_minor_units_per_million=30, output_minor_units_per_million=90
        ),
    )
    assert first is not None and first.revision == 1 and first.currency == "USD"
    again = ensure(applied, row.id)
    assert again is not None and again.revision == 1
    changed = applied.governance.save(
        row.configuration.model_copy(update={"model_id": "deepseek-other"}),
        "edit",
        applied.manager,
        uuid4(),
        row.id,
        row.revision,
    )
    stale = applied.approvals.get(row.id, applied.manager, uuid4())
    assert stale.status == "stale"
    renewed = ensure(applied, row.id)
    assert renewed is not None and renewed.status == "active" and renewed.revision == 2
    assert renewed.registry_revision == changed.revision
    assert (renewed.currency, renewed.input_minor_units_per_million) == ("USD", 30)
    assert renewed.output_minor_units_per_million == 90
    reference = ResourceReference(resource_id=uuid4(), version="2026-12")
    priced = ensure(
        applied,
        row.id,
        ModelPricing(currency="CNY", input_minor_units_per_million=0, price_reference=reference),
    )
    assert priced is not None and priced.revision == 3 and priced.price_reference == reference
    assert priced.output_minor_units_per_million == 0


def test_an_embedding_model_has_no_output_price(applied: ApprovalScenario) -> None:
    row = registry(
        applied,
        type="Embedding",
        endpoint="https://api.example.test/v1",
        provider="OpenAI-compatible",
    )
    item = ensure(applied, row.id)
    assert item is not None and item.output_minor_units_per_million is None


def test_nothing_is_recorded_without_an_address_or_permission_and_nothing_raises(
    applied: ApprovalScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    row = registry(applied)
    stranger = Subject(uuid4(), SubjectKind.HUMAN)
    assert ensure(applied, row.id, who=stranger) is None
    monkeypatch.setattr(
        applied.approvals, "_resolved", lambda endpoint, location=None, plaintext=False: ()
    )
    assert ensure(applied, row.id) is None
    assert applied.approvals.get(row.id, applied.manager, uuid4()).status == "none"
    # a later retry (the connection test start) succeeds once the address resolves
    monkeypatch.setattr(
        applied.approvals, "_resolved", lambda endpoint, location=None, plaintext=False: ADDRESS
    )
    retried = ensure(applied, row.id)
    assert retried is not None and retried.status == "active"


def test_migration_0154_down_refuses_free_approvals(applied: ApprovalScenario) -> None:
    row = registry(applied)
    assert ensure(applied, row.id) is not None
    with psycopg.connect(applied.dsn, autocommit=True) as connection:
        with pytest.raises(psycopg.errors.RaiseException, match="free or unexpiring"):
            connection.execute(DOWN)


def test_migration_0154_reverses_and_reapplies_on_an_unused_schema(
    scenario: ApprovalScenario,  # noqa: F811
) -> None:
    with psycopg.connect(scenario.dsn, autocommit=True) as connection:
        connection.execute(UP)
        connection.execute(DOWN)
        definition = connection.execute(
            "SELECT pg_get_constraintdef(oid) FROM pg_constraint WHERE conname="
            "'model_approval_input_minor_units_per_million_check'"
        ).fetchone()
        assert (
            definition is not None
            and "1" in definition[0]
            and "0" not in definition[0].split("AND")[0]
        )
        connection.execute(UP)


def test_a_failing_attempt_does_not_poison_the_surrounding_transaction(
    applied: ApprovalScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agent_platform_api.persistence.connection import platform_connection

    row = registry(applied)

    def broken(registry_id: object) -> None:
        with platform_connection(applied.dsn) as connection:
            connection.execute("SELECT * FROM platform_provider_execution.no_such_table")

    monkeypatch.setattr(applied.approvals.repository, "get", broken)
    with platform_connection(applied.dsn) as connection:
        assert ensure(applied, row.id) is None
        assert connection.execute("SELECT 1").fetchone() == (1,)


def test_migration_0154_rewrites_the_admission_guard_and_refuses_to_no_op(
    scenario: ApprovalScenario,  # noqa: F811
) -> None:
    def guard(connection: psycopg.Connection) -> str:
        row = connection.execute(
            "SELECT pg_get_functiondef('platform_provider_execution.source_guard()'::regprocedure)"
        ).fetchone()
        assert row is not None
        return str(row[0])

    with psycopg.connect(scenario.dsn, autocommit=True) as connection:
        before = guard(connection)
        assert "BETWEEN 1 AND 1000000000" in before
        connection.execute(UP)
        after = guard(connection)
        assert "BETWEEN 1 AND 1000000000" not in after.split("minor_units_per_million")[1]
        assert after.count("::bigint BETWEEN 0 AND 1000000000") == before.count(
            "::bigint BETWEEN 1 AND 1000000000"
        )
        with pytest.raises(psycopg.errors.RaiseException, match="price bounds not found"):
            connection.execute(UP.split("-- The admission guard")[1].split("\n", 1)[1])
        connection.execute(DOWN)
        assert guard(connection) == before
        with pytest.raises(psycopg.errors.RaiseException, match="price bounds not found"):
            connection.execute(DOWN[DOWN.rindex("DO $migration$") :])


def test_an_approval_whose_approver_lost_permission_is_renewed_by_the_next_save(
    applied: ApprovalScenario,
) -> None:
    from agent_platform_api.authorization.domain import (
        DecisionEffect,
        PermissionDomain,
        PermissionPolicy,
    )

    role = applied.secured.roles.create_role(code="first-approver", name="First approver")
    applied.secured.roles.assign_user(role.id, applied.secured.admin_id)

    def grant(with_use: bool) -> None:
        rules = tuple(
            PermissionPolicy(
                uuid4(), role.id, PermissionDomain.PLATFORM, action, resource,
                DecisionEffect.ALLOW, environment="TEST",
            )
            for resource, actions in (
                ("model_registry", ("read", "update")),
                ("data_egress_policy", ("read", "update")),
                ("model_credential", ("read", "use") if with_use else ("read",)),
            )
            for action in actions
        )  # fmt: skip
        applied.secured.store.replace_role_policies(
            PermissionDomain.PLATFORM,
            role.id,
            rules,
            expected_version=applied.secured.store.policy_snapshot().version,
            actor_id=applied.secured.admin_id,
        )

    row = registry(applied)
    grant(True)
    admin = Subject(applied.secured.admin_id, SubjectKind.HUMAN)
    first = ensure(applied, row.id, who=admin, token="admin-token")
    assert first is not None and first.status == "active" and first.approved_by == admin.id
    grant(False)
    with applied.secured.access.authenticated("reader-token"):
        assert (
            applied.approvals.get(row.id, applied.manager, uuid4()).status == "reapproval_required"
        )
    renewed = ensure(applied, row.id)
    assert renewed is not None and renewed.status == "active" and renewed.revision == 2
    assert renewed.approved_by == applied.manager.id


def test_the_first_approval_creates_the_platform_egress_policy_the_knowledge_setup_later_extends(
    applied: ApprovalScenario,
) -> None:
    from tools.deploy.init_content import ident

    with psycopg.connect(applied.dsn, autocommit=True) as connection:
        for table in ("outbox", "policies"):
            connection.execute(f"ALTER TABLE platform_egress.{table} DISABLE TRIGGER USER")
            connection.execute(f"DELETE FROM platform_egress.{table}")
            connection.execute(f"ALTER TABLE platform_egress.{table} ENABLE TRIGGER USER")
    assert applied.egress.policies() == ()
    row = registry(applied)
    item = ensure(applied, row.id)
    assert item is not None and item.status == "active"
    (policy,) = applied.egress.policies()
    assert policy.id == ident("policy", "knowledge") and policy.scope == "platform"
    assert policy.effect == "allow" and policy.enabled
    assert policy.destinations == (item.destination_id,)
    assert set(policy.classifications) == {"Public", "Internal"}
    other = registry(applied, name="second")
    second = ensure(applied, other.id)
    assert second is not None and second.status == "active"
    (policy,) = applied.egress.policies()
    assert set(policy.destinations) == {item.destination_id, second.destination_id}


def clear_policies(applied: ApprovalScenario) -> None:
    with psycopg.connect(applied.dsn, autocommit=True) as connection:
        for table in ("outbox", "policies"):
            connection.execute(f"ALTER TABLE platform_egress.{table} DISABLE TRIGGER USER")
            connection.execute(f"DELETE FROM platform_egress.{table}")
            connection.execute(f"ALTER TABLE platform_egress.{table} ENABLE TRIGGER USER")


def policy_tenants(applied: ApprovalScenario) -> list[object]:
    with psycopg.connect(applied.dsn) as connection:
        return [
            row[0]
            for row in connection.execute(
                "SELECT tenant_id FROM platform_egress.policies WHERE payload->>'scope'='platform'"
            )
        ]


def second_organization(applied: ApprovalScenario) -> object:
    older = uuid4()
    with psycopg.connect(applied.dsn, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO platform_organization.organizations (id,name,code,status,created_at,updated_at)"
            " VALUES (%s,'Older tenant','older-tenant','enabled','2020-01-01','2020-01-01')",
            (older,),
        )
    return older


def test_with_two_tenants_and_the_all_tenant_view_the_oldest_organization_owns_the_policy(
    applied: ApprovalScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextvars import ContextVar

    from agent_platform_api.authorization import tenancy
    from agent_platform_api.authorization.tenancy import TenantView

    clear_policies(applied)
    older = second_organization(applied)
    monkeypatch.setattr(tenancy, "_view", ContextVar("tenant_view", default=TenantView(None)))
    first = ensure(applied, registry(applied).id)
    assert first is not None and first.status == "active"
    assert policy_tenants(applied) == [older]
    second = ensure(applied, registry(applied, name="second").id)
    assert second is not None and second.status == "active"
    assert policy_tenants(applied) == [older]
    (policy,) = applied.egress.policies()
    assert set(policy.destinations) == {first.destination_id, second.destination_id}


def test_the_selected_tenant_does_not_decide_who_owns_the_platform_policy(
    applied: ApprovalScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextvars import ContextVar

    from agent_platform_api.authorization import tenancy
    from agent_platform_api.authorization.tenancy import TenantView

    clear_policies(applied)
    older = second_organization(applied)
    selected = uuid4()
    with psycopg.connect(applied.dsn, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO platform_organization.organizations (id,name,code,status,created_at,updated_at)"
            " VALUES (%s,'Chosen','chosen','enabled',now(),now())",
            (selected,),
        )
    monkeypatch.setattr(
        tenancy, "_view", ContextVar("tenant_view", default=TenantView(None, selected=selected))
    )
    item = ensure(applied, registry(applied).id)
    assert item is not None and item.status == "active"
    assert policy_tenants(applied) == [older]


def test_an_existing_platform_policy_keeps_its_owner_and_later_approvals_extend_it(
    applied: ApprovalScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    from contextvars import ContextVar

    from tools.deploy.init_content import ident

    from agent_platform_api.authorization import tenancy
    from agent_platform_api.authorization.tenancy import TenantView
    from agent_platform_api.capability.egress import EgressPolicy

    clear_policies(applied)
    second_organization(applied)
    owner = uuid4()
    with psycopg.connect(applied.dsn, autocommit=True) as connection:
        connection.execute(
            "INSERT INTO platform_organization.organizations (id,name,code,status,created_at,updated_at)"
            " VALUES (%s,'Owner B','owner-b',  'enabled',now(),now())",
            (owner,),
        )
    with tenancy.tenant_view(TenantView(None, selected=owner)):
        applied.egress.save(
            EgressPolicy(
                id=ident("policy", "knowledge"), revision=1, scope="platform", environment="TEST",
                destinations=(uuid4(),), classifications=("Public", "Internal"),
            ),
            expected=None, actor_id=applied.manager.id, trace_id=uuid4(),
        )  # fmt: skip
    monkeypatch.setattr(tenancy, "_view", ContextVar("tenant_view", default=TenantView(None)))
    item = ensure(applied, registry(applied).id)
    assert item is not None and item.status == "active"
    assert policy_tenants(applied) == [owner]
    (policy,) = applied.egress.policies()
    assert item.destination_id in policy.destinations and len(policy.destinations) == 2


def test_the_platform_owner_tenant_rule(applied: ApprovalScenario) -> None:
    from agent_platform_api.persistence.platform_owner import (
        OwnerTenantError,
        platform_owner_tenant,
    )

    clear_policies(applied)
    with psycopg.connect(applied.dsn) as connection:
        enabled = connection.execute(
            "SELECT id FROM platform_organization.organizations WHERE status='enabled' "
            "ORDER BY created_at, id LIMIT 1"
        ).fetchone()
        assert enabled is not None
        connection.execute(
            "INSERT INTO platform_organization.organizations (id,name,code,status,created_at,updated_at)"
            " VALUES (%s,'Old disabled','old-disabled','disabled','2019-01-01','2019-01-01')",
            (uuid4(),),
        )
        assert platform_owner_tenant(connection) == enabled[0]
        connection.execute("UPDATE platform_organization.organizations SET status='disabled'")
        with pytest.raises(OwnerTenantError):
            platform_owner_tenant(connection)
        connection.rollback()
    owner = second_organization(applied)
    item = ensure(applied, registry(applied).id)
    assert item is not None
    with psycopg.connect(applied.dsn) as connection:
        assert platform_owner_tenant(connection) == policy_tenants(applied)[0]
    assert owner is not None


def test_blocked_reasons_name_the_cause_and_only_appear_when_not_active(
    applied: ApprovalScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agent_platform_api.capability.egress import EgressPolicy

    row = registry(applied)
    with applied.secured.access.authenticated("reader-token"):
        none = applied.approvals.get(row.id, applied.manager, uuid4())
    assert none.status == "none" and none.blocked_reason is None
    monkeypatch.setattr(
        applied.approvals, "_resolved", lambda endpoint, location=None, plaintext=False: ()
    )
    with applied.secured.access.authenticated("reader-token"):
        blocked = applied.approvals.get(row.id, applied.manager, uuid4())
    assert blocked.blocked_reason == "approval_address_unresolved"
    assert blocked.blocked_detail == "api.deepseek.com"
    monkeypatch.setattr(
        applied.approvals, "_resolved", lambda endpoint, location=None, plaintext=False: ADDRESS
    )
    stranger = Subject(uuid4(), SubjectKind.HUMAN)
    record = applied.governance.repository.get("registry", row.id)
    assert applied.approvals._preflight(row.id, record, stranger, uuid4()) == (
        "approval_permission_missing",
        None,
    )
    with applied.secured.access.authenticated("reader-token"):
        assert applied.approvals._preflight(row.id, record, applied.manager, uuid4()) == (
            None,
            None,
        )
        applied.egress.save(
            EgressPolicy(
                id=uuid4(),
                revision=1,
                scope="platform",
                environment="TEST",
                destinations=(uuid4(),),
                classifications=("Public",),
            ),
            expected=None,
            actor_id=applied.manager.id,
            trace_id=uuid4(),
        )
        assert applied.approvals._preflight(row.id, record, applied.manager, uuid4()) == (
            "approval_egress_conflict",
            None,
        )
    with applied.secured.access.authenticated("reader-token"):
        conflicted = applied.approvals.get(row.id, applied.manager, uuid4())
    assert conflicted.blocked_reason == "approval_egress_conflict"


def test_migration_0156_targets_the_clause_of_the_current_admission_guard() -> None:
    guard_source = (ROOT / "migrations/platform/0153_intranet_provider_endpoint.up.sql").read_text()
    up = (ROOT / "migrations/platform/0156_embedding_probe_options.up.sql").read_text()
    down = (ROOT / "migrations/platform/0156_embedding_probe_options.down.sql").read_text()
    old = "AND price->'max_tokens'='null'::jsonb"
    new = "AND (NOT price ? 'max_tokens' OR price->'max_tokens'='null'::jsonb)"
    assert guard_source.count(old) == 1
    assert f"$a${old}$a$" in up and f"$b${new}$b$" in up
    assert f"$a${new}$a$" in down and f"$b${old}$b$" in down
    assert "RAISE EXCEPTION 'source_guard max_tokens clause not found'" in up


def test_migration_0157_allows_reasoning_in_the_admitted_openai_options() -> None:
    guard_source = (ROOT / "migrations/platform/0153_intranet_provider_endpoint.up.sql").read_text()
    up = (ROOT / "migrations/platform/0157_admission_reasoning.up.sql").read_text()
    down = (ROOT / "migrations/platform/0157_admission_reasoning.down.sql").read_text()
    old = "price-ARRAY['model_type','model','max_tokens',"
    new = "price-ARRAY['model_type','model','max_tokens','reasoning',"
    assert guard_source.count(old) == 1
    assert f"$a${old}$a$" in up and f"$b${new}$b$" in up
    assert f"$a${new}$a$" in down and f"$b${old}$b$" in down
    assert "RAISE EXCEPTION" in up and "RAISE EXCEPTION" in down


def test_migration_0158_relaxes_only_the_registry_type_clause_for_vision() -> None:
    guard_source = (ROOT / "migrations/platform/0153_intranet_provider_endpoint.up.sql").read_text()
    up = (ROOT / "migrations/platform/0158_vision_admission.up.sql").read_text()
    down = (ROOT / "migrations/platform/0158_vision_admission.down.sql").read_text()
    old = "AND source.configuration->>'type'=price->>'model_type'"
    new = (
        "AND (source.configuration->>'type'=price->>'model_type' OR "
        "(source.configuration->>'type'='Vision' AND price->>'model_type'='Chat'))"
    )
    assert guard_source.count(old) == 1
    assert f"$a${old}$a$" in up and f"$b${new}$b$" in up
    assert f"$a${new}$a$" in down and f"$b${old}$b$" in down
    assert "RAISE EXCEPTION" in up and "RAISE EXCEPTION" in down


def test_an_approval_made_under_another_protocol_is_replaced_by_the_next_ensure(
    applied: ApprovalScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    from agent_platform_api.model_approvals import service as approvals_service

    row = registry(applied)
    real = approvals_service.approval_protocol
    monkeypatch.setattr(
        approvals_service, "approval_protocol", lambda config: "dashscope-compatible/1"
    )
    first = ensure(applied, row.id)
    assert first is not None and first.revision == 1 and first.protocol == "dashscope-compatible/1"
    monkeypatch.setattr(approvals_service, "approval_protocol", real)
    assert applied.approvals.get(row.id, applied.manager, uuid4()).status == "reapproval_required"
    renewed = ensure(applied, row.id)
    assert renewed is not None and renewed.status == "active" and renewed.revision == 2
    assert renewed.protocol == "deepseek-chat/1"


def test_migration_0159_allows_dimensions_in_the_admitted_openai_options() -> None:
    guard_source = (ROOT / "migrations/platform/0153_intranet_provider_endpoint.up.sql").read_text()
    up = (ROOT / "migrations/platform/0159_openai_embedding_dimensions.up.sql").read_text()
    down = (ROOT / "migrations/platform/0159_openai_embedding_dimensions.down.sql").read_text()
    old = "price-ARRAY['model_type','model','max_tokens','reasoning',"
    new = "price-ARRAY['model_type','model','max_tokens','reasoning','dimensions',"
    assert guard_source.count("price-ARRAY['model_type','model','max_tokens',") == 1
    assert f"$a${old}$a$" in up and f"$b${new}$b$" in up
    assert f"$a${new}$a$" in down and f"$b${old}$b$" in down
    assert "RAISE EXCEPTION" in up and "RAISE EXCEPTION" in down


def test_migration_0160_allows_a_colon_in_the_admitted_model_name() -> None:
    guard_source = (ROOT / "migrations/platform/0153_intranet_provider_endpoint.up.sql").read_text()
    up = (ROOT / "migrations/platform/0160_model_id_colon.up.sql").read_text()
    down = (ROOT / "migrations/platform/0160_model_id_colon.down.sql").read_text()
    old = "price->>'model' ~ '^[A-Za-z0-9][A-Za-z0-9._/-]*$'"
    new = "price->>'model' ~ '^[A-Za-z0-9][A-Za-z0-9._:/-]*$'"
    assert guard_source.count(old) == 1
    assert f"$a${old}$a$" in up and f"$b${new}$b$" in up
    assert f"$a${new}$a$" in down and f"$b${old}$b$" in down
    assert "RAISE EXCEPTION" in up and "RAISE EXCEPTION" in down


def test_the_openai_options_accept_a_colon_and_the_deepseek_options_do_not() -> None:
    from agent_platform_api.provider_boundary import DeepSeekChatOptions, OpenAICompatibleOptions

    price = ResourceReference(resource_id=uuid4(), version="p1")
    valid = datetime.now(UTC) + timedelta(days=1)
    for model in ("mimo-v2.6:9b", "qwen3:8b", "llama3.1:8b-instruct-q4_K_M"):
        OpenAICompatibleOptions(
            model_type="Chat",
            model=model,
            input_minor_units_per_million=0,
            output_minor_units_per_million=0,
            price_reference=price,
            price_valid_until=valid,
        )
    for bad in ("a b", ":x", "x;y"):
        with pytest.raises(ValueError):
            OpenAICompatibleOptions(
                model_type="Chat",
                model=bad,
                input_minor_units_per_million=0,
                output_minor_units_per_million=0,
                price_reference=price,
                price_valid_until=valid,
            )
    with pytest.raises(ValueError):
        DeepSeekChatOptions(
            model="a:b",
            input_minor_units_per_million=0,
            output_minor_units_per_million=0,
            price_reference=price,
            price_valid_until=valid,
        )


def test_migration_0168_allows_the_plaintext_acknowledgement_in_admitted_options() -> None:
    up = (ROOT / "migrations/platform/0168_plaintext_public_http.up.sql").read_text()
    down = (ROOT / "migrations/platform/0168_plaintext_public_http.down.sql").read_text()
    old = "price-ARRAY['model_type','model','max_tokens','reasoning','dimensions',"
    new = "price-ARRAY['model_type','model','max_tokens','reasoning','dimensions','allow_plaintext_public_http',"
    assert f"$a${old}$a$" in up and f"$b${new}$b$" in up
    assert f"$a${new}$a$" in down and f"$b${old}$b$" in down
    assert "RAISE EXCEPTION" in up and "RAISE EXCEPTION" in down
