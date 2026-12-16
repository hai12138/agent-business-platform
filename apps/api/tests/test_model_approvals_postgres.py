"""CR-PLATFORM-SIMPLIFY-001 3b-3a model usage approvals; fresh isolated PG."""

import os
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import psycopg
import pytest
from pydantic import SecretStr
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import database as database
from test_agent_assembly import agent_database as agent_database
from test_business_postgres import modeling_database as modeling_database
from test_business_publication import publication_database as publication_database
from test_model_governance_domain import model
from test_runtime_postgres import runtime_database as runtime_database
from tools.isolated_test_database import owned_mode

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.model_approvals.domain import (
    ApprovalError,
    ModelApprovalItem,
    RevokeModelApproval,
    SaveModelApproval,
)
from agent_platform_api.model_approvals.service import ModelApprovalService
from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority
from agent_platform_api.model_credentials.domain import ProvisionCredential
from agent_platform_api.model_credentials.repository import PostgresCredentialRepository
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_credentials.store import MemoryCredentialStore
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.egress_migrations import EgressMigrationRunner
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.model_approval_repository import (
    PostgresModelApprovalRepository,
)
from agent_platform_api.persistence.model_credential_migrations import (
    ModelCredentialMigrationRunner,
)
from agent_platform_api.persistence.model_governance_migrations import (
    ModelGovernanceMigrationRunner,
)
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)
from agent_platform_api.persistence.provider_execution_migrations import (
    ProviderExecutionMigrationRunner,
)
from agent_platform_api.provider_execution.approval_reader import ModelApprovalReader

pytestmark = pytest.mark.skipif(
    os.environ.get("S1_TEST_DATABASE_URL") is None and not owned_mode(),
    reason="isolated DB required",
)

DEEPSEEK = {
    "provider": "DeepSeek",
    "endpoint": "https://api.deepseek.com/chat/completions",
}


@dataclass
class ApprovalScenario:
    dsn: str
    secured: SecuredHttp
    approvals: ModelApprovalService
    governance: ModelGovernanceService
    credentials: ModelCredentialService
    egress: PostgresEgressRepository

    @property
    def admin(self) -> Subject:
        return Subject(self.secured.admin_id, SubjectKind.HUMAN)

    @property
    def manager(self) -> Subject:
        return Subject(self.secured.reader_id, SubjectKind.HUMAN)


@pytest.fixture
def scenario(agent_database: str, secured: SecuredHttp) -> Iterator[ApprovalScenario]:
    runner = ModelGovernanceMigrationRunner(agent_database)
    credential_runner = ModelCredentialMigrationRunner(agent_database)
    provider_runner = ProviderExecutionMigrationRunner(agent_database)
    egress_runner = EgressMigrationRunner(agent_database)
    runner.up()
    credential_runner.up()
    provider_runner.up()
    egress_owned = not egress_runner.is_applied()
    if egress_owned:
        egress_runner.up()
    governance = ModelGovernanceService(
        PostgresModelGovernanceRepository(agent_database), secured.access
    )
    egress = PostgresEgressRepository(agent_database)
    egress.save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="platform",
            environment="TEST",
            destinations=(uuid4(),),
            classifications=("Public",),
            effect="allow",
            enabled=True,
        ),
        expected=None,
        actor_id=secured.admin_id,
        trace_id=uuid4(),
    )
    service = ModelApprovalService(
        PostgresModelApprovalRepository(agent_database),
        governance.repository,
        secured.access,
        egress,
    )
    credentials = ModelCredentialService(
        PostgresCredentialRepository(agent_database),
        PlatformCredentialAuthority(secured.access),
        MemoryCredentialStore(),
        _Transport(),
    )
    secured.app.state.model_governance = governance
    secured.app.state.model_approvals = service
    role = secured.roles.create_role(code="approval-manager", name="Approval manager")
    secured.roles.assign_user(role.id, secured.reader_id)
    rules = tuple(
        PermissionPolicy(
            uuid4(),
            role.id,
            PermissionDomain.PLATFORM,
            action,
            resource,
            DecisionEffect.ALLOW,
            environment="TEST",
        )
        for resource, actions in (
            ("model_registry", ("read", "create", "update")),
            ("data_egress_policy", ("read", "update")),
            ("model_credential", ("read", "provision", "use", "revoke")),
        )
        for action in actions
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        role.id,
        rules,
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    try:
        yield ApprovalScenario(agent_database, secured, service, governance, credentials, egress)
    finally:
        provider_runner.down()
        credential_runner.down()
        if egress_owned:
            egress_runner.down()
        runner.down()


def registry(scenario: ApprovalScenario, **changes: object):
    configuration = model().model_copy(update={**DEEPSEEK, **changes})
    return scenario.governance.save(configuration, "synthetic registry", scenario.manager, uuid4())


def body(**changes: object) -> SaveModelApproval:
    values = {
        "expected_revision": None,
        "allowed_addresses": ["93.184.216.34"],
        "currency": "CNY",
        "input_minor_units_per_million": 200,
        "output_minor_units_per_million": 800,
        "price_reference": {"resource_id": str(uuid4()), "version": "test-price-1"},
        "valid_until": datetime.now(UTC) + timedelta(days=30),
        "purposes": ["connection_test", "business_analysis"],
        "reason": "synthetic approval",
    }
    values.update(changes)
    return SaveModelApproval.model_validate(values)


def addresses(scenario: ApprovalScenario, endpoint: str = DEEPSEEK["endpoint"]) -> list[str]:
    host = endpoint.split("/")[2]
    import socket
    from ipaddress import ip_address

    answers = socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)
    return sorted(
        {
            str(ip_address(row[4][0]))
            for row in answers
            if ip_address(row[4][0]).is_global and not ip_address(row[4][0]).is_multicast
        }
    )


class _Transport:
    evidence_kind = "synthetic_transport"

    def run(self, probe: object, secret: SecretStr) -> object:
        from agent_platform_api.model_credentials.domain import SyntheticResult

        return SyntheticResult(True)


def credential(scenario: ApprovalScenario, record) -> None:
    scenario.credentials.provision(
        record.id,
        ProvisionCredential(
            expected_revision=record.revision,
            secret=SecretStr("synthetic-test-material-ONLY"),
            reason="Synthetic input",
            idempotency_key=uuid4(),
        ),
        scenario.manager,
        uuid4(),
    )


def approve(
    scenario: ApprovalScenario, registry_id: object, command: SaveModelApproval
) -> ModelApprovalItem:
    with scenario.secured.access.authenticated("reader-token"):
        return scenario.approvals.save(registry_id, command, scenario.manager, uuid4())


def test_get_reports_none_without_approval(scenario: ApprovalScenario) -> None:
    row = registry(scenario)
    item = scenario.approvals.get(row.id, scenario.manager, uuid4())
    assert item.status == "none" and item.revision == 0 and item.registry_revision == row.revision


def test_save_get_and_reader_roundtrip(scenario: ApprovalScenario) -> None:
    row = registry(scenario)
    resolved = addresses(scenario)
    credential(scenario, row)
    saved = approve(scenario, row.id, body(allowed_addresses=resolved))
    assert saved.status == "active" and saved.revision == 1
    assert saved.protocol == "deepseek-chat/1" and saved.purposes == (
        "connection_test",
        "business_analysis",
    )
    assert saved.destination_id is not None
    current = scenario.approvals.get(row.id, scenario.manager, uuid4())
    assert current.status == "active" and current.revision == 1
    policy = ModelApprovalReader(scenario.dsn).read(row.id)
    assert policy is not None
    assert policy.registry_id == row.id and policy.protocol == "deepseek-chat/1"
    assert policy.allow_analyst is True
    assert policy.allowed_addresses == tuple(resolved)
    assert policy.max_cost_minor_units == 500 and policy.total_minor_units == 20000
    assert policy.attempt_limit == 100
    # No output cap is read from the approval or registry: the model maximum applies.
    assert policy.deepseek is not None and policy.deepseek.max_tokens is None
    with psycopg.connect(scenario.dsn) as connection:
        operations = connection.execute(
            "SELECT operation FROM platform_provider_execution.model_approval_outbox"
        ).fetchall()
        destinations = connection.execute(
            "SELECT payload->'destinations' FROM platform_egress.policies "
            "WHERE payload->>'scope'='platform'"
        ).fetchall()
    assert operations == [("approval.set",)]
    assert any(str(saved.destination_id) in dest for (dest,) in destinations)


def test_revision_conflict_and_update(scenario: ApprovalScenario) -> None:
    row = registry(scenario)
    resolved = addresses(scenario)
    approve(scenario, row.id, body(allowed_addresses=resolved))
    with pytest.raises(ApprovalError, match="model_approval_revision_conflict"):
        approve(
            scenario,
            row.id,
            body(expected_revision=0, allowed_addresses=resolved, reason="stale write"),
        )
    updated = approve(
        scenario,
        row.id,
        body(expected_revision=1, allowed_addresses=resolved, reason="renewed"),
    )
    assert updated.revision == 2 and updated.status == "active"
    with psycopg.connect(scenario.dsn) as connection:
        count = connection.execute(
            "SELECT count(*) FROM platform_provider_execution.model_approval_revision "
            "WHERE registry_id=%s",
            (row.id,),
        ).fetchone()[0]
    assert count == 2


def test_addresses_must_be_subset_of_resolution_only_for_a_local_model(
    scenario: ApprovalScenario,
) -> None:
    # A cloud host rotates addresses: a recorded public address that is not in the current
    # resolution is accepted (the dispatch-time resolution is what must be public).
    cloud = registry(scenario)
    assert approve(scenario, cloud.id, body()).status == "active"
    local = registry(
        scenario, location="local", endpoint="http://127.0.0.1:9/v1", provider="OpenAI-compatible"
    )
    with pytest.raises(ApprovalError, match="model_approval_addresses_changed"):
        approve(scenario, local.id, body(allowed_addresses=["127.0.0.2"]))


def test_unsupported_protocol_rejected(scenario: ApprovalScenario) -> None:
    row = registry(scenario, location="local")
    with pytest.raises(ApprovalError, match="model_approval_protocol_unsupported"):
        approve(scenario, row.id, body())


def test_valid_until_must_be_future_and_type_prices(scenario: ApprovalScenario) -> None:
    row = registry(scenario)
    resolved = addresses(scenario)
    with pytest.raises(ApprovalError, match="model_approval_invalid"):
        approve(
            scenario,
            row.id,
            body(
                allowed_addresses=resolved,
                valid_until=datetime.now(UTC) - timedelta(days=1),
            ),
        )
    embedding = registry(scenario, type="Embedding", endpoint="https://api.example.test/v1")
    with pytest.raises(ApprovalError, match="model_approval_invalid"):
        approve(
            scenario,
            embedding.id,
            body(),
        )


def test_revoke_and_stale(scenario: ApprovalScenario) -> None:
    row = registry(scenario)
    resolved = addresses(scenario)
    credential(scenario, row)
    approve(scenario, row.id, body(allowed_addresses=resolved))
    revoked = scenario.approvals.revoke(
        row.id,
        RevokeModelApproval(expected_revision=1, reason="operator request"),
        scenario.manager,
        uuid4(),
    )
    assert revoked.status == "revoked" and revoked.revoked is True
    assert ModelApprovalReader(scenario.dsn).read(row.id) is None
    approve(
        scenario,
        row.id,
        body(expected_revision=2, allowed_addresses=resolved, reason="re-approved"),
    )
    live = scenario.approvals.get(row.id, scenario.manager, uuid4())
    scenario.governance.save(
        model().model_copy(update={**DEEPSEEK, "name": "Renamed"}),
        "rename",
        scenario.manager,
        uuid4(),
        identity=row.id,
        expected=live.registry_revision,
    )
    item = scenario.approvals.get(row.id, scenario.manager, uuid4())
    assert item.status == "stale"
    assert ModelApprovalReader(scenario.dsn).read(row.id) is None


def test_unauthorized_denied(scenario: ApprovalScenario) -> None:
    row = registry(scenario)
    outsider = Subject(uuid4(), SubjectKind.SERVICE)
    with pytest.raises(AccessDeniedError):
        scenario.approvals.get(row.id, outsider, uuid4())


def test_reasoning_reaches_the_admitted_options_and_a_change_is_a_new_revision(
    scenario: ApprovalScenario,
) -> None:
    endpoint = "https://api.deepseek.com/v1"
    row = registry(scenario, provider="OpenAI-compatible", endpoint=endpoint, reasoning="qwen")
    credential(scenario, row)
    approve(scenario, row.id, body(allowed_addresses=addresses(scenario, endpoint)))
    policy = ModelApprovalReader(scenario.dsn).read(row.id)
    assert policy is not None and policy.protocol == "openai-compatible/1"
    assert policy.openai_compatible is not None and policy.openai_compatible.reasoning == "qwen"
    live = scenario.approvals.get(row.id, scenario.manager, uuid4())
    scenario.governance.save(
        model().model_copy(
            update={
                "provider": "OpenAI-compatible",
                "endpoint": endpoint,
                "reasoning": "openai_effort",
            }
        ),
        "change reasoning",
        scenario.manager,
        uuid4(),
        identity=row.id,
        expected=live.registry_revision,
    )
    assert scenario.approvals.get(row.id, scenario.manager, uuid4()).status == "stale"
    assert ModelApprovalReader(scenario.dsn).read(row.id) is None


def test_every_bailian_type_uses_the_openai_compatible_path() -> None:
    from agent_platform_api.model_governance.domain import ModelConfiguration
    from agent_platform_api.provider_execution.readiness import approval_protocol

    def config(kind: str, **extra: object) -> ModelConfiguration:
        return ModelConfiguration.model_validate(
            {
                "name": "百炼", "provider": "阿里百炼", "model_id": "qwen-plus",
                "endpoint": "https://dashscope.aliyuncs.com/compatible-mode/v1",
                "type": kind, "location": "cloud", "environment": "TEST",
                "credential_reference": None, **extra,
            }
        )  # fmt: skip

    assert approval_protocol(config("Chat", reasoning="qwen")) == "openai-compatible/1"
    for kind in ("Embedding", "Reranker"):
        assert approval_protocol(config(kind)) == "openai-compatible/1"
    # Vision is text in, text out: it takes the chat path.
    assert approval_protocol(config("Vision")) == "openai-compatible/1"
    generic = config("Vision").model_copy(
        update={"provider": "OpenAI-compatible", "endpoint": "https://api.example.com/v1"}
    )
    assert approval_protocol(generic) == "openai-compatible/1"
    with pytest.raises(ValueError):
        config("Embedding", reasoning="qwen")


def test_a_vision_model_is_approved_with_chat_options(scenario: ApprovalScenario) -> None:
    endpoint = "https://api.deepseek.com/v1"
    row = registry(scenario, provider="OpenAI-compatible", endpoint=endpoint, type="Vision")
    credential(scenario, row)
    approve(scenario, row.id, body(allowed_addresses=addresses(scenario, endpoint)))
    policy = ModelApprovalReader(scenario.dsn).read(row.id)
    assert policy is not None and policy.protocol == "openai-compatible/1"
    assert policy.openai_compatible is not None and policy.openai_compatible.model_type == "Chat"
    assert policy.openai_compatible.max_tokens is None
    assert policy.openai_compatible.output_minor_units_per_million == 800


def test_a_bailian_embedding_is_approved_with_its_type_and_dimensions(
    scenario: ApprovalScenario,
) -> None:
    endpoint = "https://dashscope.aliyuncs.com/compatible-mode/v1"
    row = registry(
        scenario, provider="阿里百炼", endpoint=endpoint, type="Embedding",
        model_id="text-embedding-v4", embedding_dimensions=1024,
    )  # fmt: skip
    credential(scenario, row)
    approve(
        scenario,
        row.id,
        body(allowed_addresses=addresses(scenario, endpoint), output_minor_units_per_million=None),
    )
    policy = ModelApprovalReader(scenario.dsn).read(row.id)
    assert policy is not None and policy.protocol == "openai-compatible/1"
    options = policy.openai_compatible
    assert options is not None and options.model_type == "Embedding" and options.dimensions == 1024
    assert options.output_minor_units_per_million is None
    assert policy.embedding is None


@pytest.mark.parametrize("model_id", ["mimo-v2.6:9b", "qwen3:8b", "llama3.1:8b-instruct-q4_K_M"])
def test_a_local_model_id_with_a_colon_is_approved_and_readable(
    scenario: ApprovalScenario, model_id: str
) -> None:
    row = registry(
        scenario, provider="OpenAI-compatible-local", location="local", model_id=model_id,
        endpoint="http://127.0.0.1:11434/v1",
    )  # fmt: skip
    credential(scenario, row)
    approve(scenario, row.id, body(allowed_addresses=["127.0.0.1"]))
    policy = ModelApprovalReader(scenario.dsn).read(row.id)
    assert policy is not None and policy.openai_compatible is not None
    assert policy.openai_compatible.model == model_id


def test_an_unusable_model_id_is_reported_as_such_and_not_as_a_missing_approval(
    scenario: ApprovalScenario, caplog: pytest.LogCaptureFixture
) -> None:
    from agent_platform_api.provider_execution import approval_issue

    row = registry(
        scenario, provider="OpenAI-compatible-local", location="local", model_id="bad id",
        endpoint="http://127.0.0.1:11434/v1",
    )  # fmt: skip
    credential(scenario, row)
    approve(scenario, row.id, body(allowed_addresses=["127.0.0.1"]))
    with caplog.at_level("WARNING"):
        assert ModelApprovalReader(scenario.dsn).read(row.id) is None
    assert approval_issue.read(row.id) == "model_id_unsupported"
    assert "model_approval_unusable code=model_id_unsupported" in caplog.text
    assert "bad id" not in caplog.text
    live = scenario.approvals.get(row.id, scenario.manager, uuid4())
    scenario.governance.save(
        row.configuration.model_copy(update={"model_id": "qwen3:8b"}),
        "fix",
        scenario.manager,
        uuid4(),
        identity=row.id,
        expected=live.registry_revision,
    )
    assert ModelApprovalReader(scenario.dsn).read(row.id) is None  # stale until re-approved
    assert approval_issue.read(row.id) is None


def _resolve_to(monkeypatch: pytest.MonkeyPatch, *addresses: str) -> None:
    import socket

    from agent_platform_api.provider_execution.location import clear_cache

    clear_cache()
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", (item, 443)) for item in addresses]
    )


def test_a_public_https_tunnel_with_the_local_preset_is_approved_as_a_cloud_model(
    scenario: ApprovalScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    _resolve_to(monkeypatch, "93.184.216.34")
    row = registry(
        scenario, provider="OpenAI-compatible-local", location="local", model_id="mimo-v2.6:9b",
        endpoint="https://code-cave.nat100.top/v1",
    )  # fmt: skip
    credential(scenario, row)
    item = approve(scenario, row.id, body(allowed_addresses=["93.184.216.34"]))
    assert item.status == "active" and item.protocol == "openai-compatible/1"
    policy = ModelApprovalReader(scenario.dsn).read(row.id)
    assert policy is not None and policy.openai_compatible is not None
    assert policy.openai_compatible.model == "mimo-v2.6:9b"
    assert policy.allowed_addresses == ("93.184.216.34",)


@pytest.mark.parametrize(
    ("addresses", "endpoint", "reason"),
    [
        (("93.184.216.34",), "http://code-cave.nat100.top/v1", "endpoint_http_requires_private"),
        (("93.184.216.34", "192.168.1.20"), "https://code-cave.nat100.top/v1", "endpoint_mixed_addresses"),
        (("169.254.169.254",), "https://code-cave.nat100.top/v1", "endpoint_not_allowed"),
    ],
)  # fmt: skip
def test_an_address_problem_is_named_instead_of_a_generic_protocol_refusal(
    scenario: ApprovalScenario,
    monkeypatch: pytest.MonkeyPatch,
    addresses: tuple[str, ...],
    endpoint: str,
    reason: str,
) -> None:
    _resolve_to(monkeypatch, *addresses)
    row = registry(
        scenario, provider="OpenAI-compatible-local", location="local", model_id="m", endpoint=endpoint
    )  # fmt: skip
    credential(scenario, row)
    item = scenario.approvals.get(row.id, scenario.manager, uuid4())
    assert item.status == "none" and item.blocked_reason == reason


def test_a_public_plain_http_model_is_approved_only_with_the_owner_acknowledgement(
    scenario: ApprovalScenario, monkeypatch: pytest.MonkeyPatch
) -> None:
    """CR-MODEL-PUBLIC-HTTP-20261216."""
    _resolve_to(monkeypatch, "93.184.216.34")
    plain = registry(
        scenario, provider="OpenAI-compatible-local", location="local", model_id="m",
        endpoint="http://models.example.test:20090/v1",
    )  # fmt: skip
    credential(scenario, plain)
    refused = scenario.approvals.get(plain.id, scenario.manager, uuid4())
    assert refused.status == "none" and refused.blocked_reason == "endpoint_http_requires_private"
    row = registry(
        scenario, provider="OpenAI-compatible-local", location="cloud", model_id="m",
        endpoint="http://93.184.216.34:20090/v1", allow_plaintext_public_http=True,
    )  # fmt: skip
    credential(scenario, row)
    item = approve(scenario, row.id, body(allowed_addresses=["93.184.216.34"]))
    assert item.status == "active" and item.protocol == "openai-compatible/1"
    policy = ModelApprovalReader(scenario.dsn).read(row.id)
    assert policy is not None and policy.openai_compatible is not None
    assert policy.openai_compatible.allow_plaintext_public_http is True
