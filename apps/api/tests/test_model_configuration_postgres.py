"""Fresh isolated ARM database; synthetic credentials/transport only, retained after test."""

import os
from collections.abc import Iterator
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from inspect import unwrap
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from pydantic import SecretStr
from test_access_http import secured as secured_fixture
from test_analyst_service import grant_modeling
from test_deepseek_protocol import configured
from test_manual_probe_postgres import command
from test_provider_execution_postgres import SyntheticExecution
from tools.isolated_test_database import OwnedTestDatabase, isolated_test_database, owned_mode

from agent_platform_api.analyst.application import AnalystApplication
from agent_platform_api.analyst.domain import (
    AnalystMessageRequest,
    AnalystStart,
    ProviderAnalystTurn,
)
from agent_platform_api.analyst.provider_service import ProviderAnalystService
from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    Subject,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.business.service import ModelingService
from agent_platform_api.capability.egress import EgressPolicy
from agent_platform_api.model_credentials.authority import PlatformCredentialAuthority
from agent_platform_api.model_credentials.configuration import (
    ModelConfigurationService,
    SaveConfiguration,
)
from agent_platform_api.model_credentials.domain import CredentialError
from agent_platform_api.model_credentials.ports import CredentialStore
from agent_platform_api.model_credentials.repository import PostgresCredentialRepository
from agent_platform_api.model_credentials.service import ModelCredentialService
from agent_platform_api.model_credentials.store import MemoryCredentialStore
from agent_platform_api.model_governance.domain import (
    MetadataRecord,
    ModelCallSettings,
    ModelConfiguration,
)
from agent_platform_api.model_governance.service import ModelGovernanceService
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.agent_migrations import AgentMigrationRunner
from agent_platform_api.persistence.analyst_lifecycle_migrations import (
    AnalystLifecycleMigrationRunner,
)
from agent_platform_api.persistence.analyst_migrations import AnalystMigrationRunner
from agent_platform_api.persistence.analyst_provider_migrations import (
    AnalystProviderMigrationRunner,
)
from agent_platform_api.persistence.analyst_repository import PostgresAnalystRepository
from agent_platform_api.persistence.business_migrations import BusinessMigrationRunner
from agent_platform_api.persistence.business_repository import PostgresBusinessRepository
from agent_platform_api.persistence.connection_provider_migrations import (
    ConnectionProviderMigrationRunner,
)
from agent_platform_api.persistence.egress_migrations import EgressMigrationRunner
from agent_platform_api.persistence.egress_repository import PostgresEgressRepository
from agent_platform_api.persistence.migrations import (
    MIGRATION_ROOT,
    MigrationRunner,
    OrganizationMigrationRunner,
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
from agent_platform_api.persistence.publication_migrations import PublicationMigrationRunner
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner
from agent_platform_api.persistence.runtime_migrations import RuntimeMigrationRunner
from agent_platform_api.provider_boundary import ProviderBoundaryError
from agent_platform_api.provider_execution.configured_model import (
    ConfiguredModelRuntime,
    ModelExecutionPolicy,
)

DSN = os.environ.get("MODEL_FORM_TEST_DSN")
pytestmark = pytest.mark.skipif(
    DSN is None and not owned_mode(), reason="explicit fresh isolated model form DB required"
)


def form_configuration(record: MetadataRecord) -> ModelConfiguration:
    assert isinstance(record.configuration, ModelConfiguration)
    return record.configuration


@pytest.fixture
def model_database() -> Iterator[OwnedTestDatabase | None]:
    with isolated_test_database("model_form_v2_test_" + uuid4().hex, DSN) as target:
        yield target


def test_form_optional_key_retention_exact_test_qualification_and_existing_llm_chain(
    tmp_path, model_database: OwnedTestDatabase | None, encrypted=False
):
    dsn = model_database.dsn if model_database is not None else DSN
    assert dsn
    target = conninfo_to_dict(dsn)
    if model_database is not None:
        model_database.validate(dsn)
    else:
        assert dsn
        target = conninfo_to_dict(dsn)
        assert (target["host"], target["port"], target["user"]) == (
            "127.0.0.1",
            "55434",
            "local_platform",
        )
    database_name = target["dbname"]
    assert isinstance(database_name, str)
    assert database_name.startswith("model_form_v2_test_")
    with psycopg.connect(dsn) as c:
        assert c.execute(
            "SELECT count(*) FROM information_schema.schemata WHERE schema_name LIKE 'platform_%'"
        ).fetchone() == (0,)
    for runner in (
        MigrationRunner,
        OrganizationMigrationRunner,
        RoleMigrationRunner,
        AccessMigrationRunner,
        BusinessMigrationRunner,
        RuntimeMigrationRunner,
        PublicationMigrationRunner,
        AgentMigrationRunner,
        ModelGovernanceMigrationRunner,
        ModelCredentialMigrationRunner,
        EgressMigrationRunner,
        AnalystMigrationRunner,
        AnalystLifecycleMigrationRunner,
        ProviderExecutionMigrationRunner,
        AnalystProviderMigrationRunner,
        ConnectionProviderMigrationRunner,
    ):
        runner(dsn).up()
    with psycopg.connect(dsn) as c:
        c.execute((MIGRATION_ROOT / "0071_model_configuration_binding.up.sql").read_text())
        if encrypted:
            c.execute((MIGRATION_ROOT / "0072_encrypted_model_credentials.up.sql").read_text())
            c.execute((MIGRATION_ROOT / "0072_encrypted_model_credentials.down.sql").read_text())
            c.execute((MIGRATION_ROOT / "0072_encrypted_model_credentials.up.sql").read_text())
    secured = unwrap(secured_fixture)(dsn)
    role = secured.roles.create_role(code="model-form", name="Synthetic model menu")
    secured.roles.assign_user(role.id, secured.reader_id)
    menu = PermissionPolicy(
        uuid4(),
        role.id,
        PermissionDomain.PLATFORM,
        "access",
        "menu_models",
        DecisionEffect.ALLOW,
        environment="TEST",
    )

    def grant(policies):
        secured.store.replace_role_policies(
            PermissionDomain.PLATFORM,
            role.id,
            policies,
            expected_version=secured.store.policy_snapshot().version,
            actor_id=secured.admin_id,
        )

    grant((menu,))
    actor = Subject(secured.reader_id, SubjectKind.HUMAN)
    metadata = ModelGovernanceService(PostgresModelGovernanceRepository(dsn), secured.access)
    store: CredentialStore = MemoryCredentialStore()
    if encrypted:
        from test_encrypted_credentials import synthetic_key_file

        from agent_platform_api.model_credentials.encrypted_store import EncryptedCredentialStore

        key_file = synthetic_key_file(tmp_path)
        store = EncryptedCredentialStore(dsn, key_file)
    credentials = ModelCredentialService(
        PostgresCredentialRepository(dsn),
        PlatformCredentialAuthority(secured.access),
        store,
    )
    forms = ModelConfigurationService(metadata, credentials)
    secured.app.state.model_governance = metadata
    secured.app.state.model_credentials = credentials
    config = ModelConfiguration(
        name="Synthetic display name",
        provider="DeepSeek",
        model_id="deepseek-reviewed-fixture",
        endpoint="https://api.deepseek.com/chat/completions",
        type="Chat",
        location="cloud",
        environment="TEST",
    )
    from concurrent.futures import ThreadPoolExecutor

    create = SaveConfiguration(configuration=config)
    with ThreadPoolExecutor(max_workers=2) as pool:
        created = list(pool.map(lambda _: forms.save(None, create, actor, uuid4()), range(2)))
    row = created[0]
    assert created[0] == created[1]
    assert form_configuration(row).call_settings == ModelCallSettings()
    assert forms.save(None, create, actor, uuid4()) == row
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT count(*) FROM platform_model_governance.registry").fetchone() == (
            1,
        )

    assert credentials.state(row.id, actor, uuid4()).status == "missing"
    import json

    from test_model_credential_ingress import assert_private, request

    payload = json.dumps(
        {"configuration": config.model_dump(mode="json"), "expected_revision": row.revision}
    ).encode()
    endpoint = f"/v1/model-registry/{row.id}/configuration"
    for extra, status in (({"token": None}, 401), ({"scheme": "http"}, 400)):
        response = request(secured.app, path=endpoint, chunks=(payload,), **extra)
        assert response[0] == status
        assert_private(response[2])
    response = request(secured.app, path=endpoint, chunks=(payload,))
    assert response[0] == 200 and response[1]["revision"] == row.revision
    assert_private(response[2])
    response = request(
        secured.app, path=endpoint, chunks=(payload[:-1] + b',"secret":"bad key contains spaces"}',)
    )
    assert response[0] == 422 and "bad key" not in str(response[1])
    row = forms.save(
        row.id,
        SaveConfiguration(
            configuration=config,
            expected_revision=row.revision,
            secret=SecretStr("synthetic-key-only"),
        ),
        actor,
        uuid4(),
    )
    row = forms.save(
        row.id,
        SaveConfiguration(
            configuration=form_configuration(row).model_copy(
                update={
                    "call_settings": ModelCallSettings(timeout_seconds=7, max_output_tokens=256)
                }
            ),
            expected_revision=row.revision,
        ),
        actor,
        uuid4(),
    )
    first = credentials.state(row.id, actor, uuid4())
    assert first.status == "available"
    row = forms.save(
        row.id,
        SaveConfiguration(
            configuration=form_configuration(row),
            expected_revision=row.revision,
            secret=SecretStr(""),
        ),
        actor,
        uuid4(),
    )
    assert credentials.state(row.id, actor, uuid4()) == first
    row = forms.save(
        row.id,
        SaveConfiguration(
            configuration=form_configuration(row).model_copy(update={"name": "Renamed synthetic"}),
            expected_revision=row.revision,
        ),
        actor,
        uuid4(),
    )
    assert form_configuration(row).call_settings == ModelCallSettings(
        timeout_seconds=7, max_output_tokens=256
    )
    second = credentials.state(row.id, actor, uuid4())
    assert (
        second.status == "available"
        and second.expires_at == first.expires_at
        and second.generation != first.generation
    )
    if encrypted:
        from test_encrypted_credentials import verify_restart_restore_and_failure

        verify_restart_restore_and_failure(
            credentials, metadata, row, actor, dsn, tmp_path, key_file, model_database
        )
    provider = configured()
    assert provider.deepseek is not None
    policy = ModelExecutionPolicy(
        id=uuid4(),
        purpose="configured_model_execution",
        registry_id=row.id,
        execution_approval_reference="isolated synthetic only",
        allow_analyst=True,
        endpoint=config.endpoint,
        provider=ResourceReference(resource_id=uuid4(), version="1"),
        destination=ResourceReference(resource_id=uuid4(), version="1"),
        budget=ResourceReference(resource_id=uuid4(), version="1"),
        currency="USD",
        max_cost_minor_units=10,
        total_minor_units=100,
        attempt_limit=10,
        deepseek=provider.deepseek.model_copy(update={"model": config.model_id}),
        allowed_addresses=("1.1.1.1",),
        expires_at=datetime.now(UTC) + timedelta(minutes=10),
        approved_by="synthetic fixture",
        approval_reference="no actual external permission",
    )
    egress = PostgresEgressRepository(dsn)
    egress.save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="platform",
            environment="TEST",
            destinations=(policy.destination.resource_id,),
            classifications=("Public",),
        ),
        expected=None,
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    transport = SyntheticExecution()
    runtime = ConfiguredModelRuntime(
        dsn, credentials, secured.access, lambda _registry_id: policy, transport
    )
    from agent_platform_api.provider_execution.readiness import ProbeDiagnostics

    readiness = ProbeDiagnostics(credentials, metadata.repository, egress, runtime).read(
        row.id, actor
    )
    assert next(c for c in readiness.checks if c.key == "binding").code == (
        "binding_created_on_confirmation"
    )
    assert transport.sent == 0
    assert not runtime.qualification(row.id, actor, uuid4()).runtime_eligible
    cmd = command(runtime.offer(row.id, actor, uuid4()))
    accepted = runtime.confirm(row.id, cmd, actor, uuid4())
    assert runtime.thread is not None
    runtime.thread.join(10)
    qualified = runtime.qualification(row.id, actor, uuid4())
    assert qualified.test is not None
    assert qualified.test.status == "passed" and qualified.runtime_eligible and transport.sent == 1
    saved_test = credentials.repository.test(accepted.id)
    assert saved_test is not None and saved_test.provider_admission_id is not None
    admission = runtime.repository.admission(saved_test.provider_admission_id)
    assert admission is not None and admission.configuration.deepseek is not None
    assert admission.configuration.timeout_seconds == 7
    assert admission.configuration.deepseek.max_tokens == 256
    assert runtime.confirm(row.id, cmd, actor, uuid4()).id == accepted.id and transport.sent == 1
    other = forms.save(
        None,
        SaveConfiguration(
            configuration=config.model_copy(update={"name": "Other fixture"}),
            secret=SecretStr("synthetic-other-key"),
        ),
        actor,
        uuid4(),
    )
    credentials.state(other.id, actor, uuid4())
    with pytest.raises(CredentialError, match="connection_test_unconfigured"):
        runtime.offer(other.id, actor, uuid4())
    assert transport.sent == 1
    other_policy = policy.model_copy(update={"id": uuid4(), "registry_id": other.id})
    other_runtime = ConfiguredModelRuntime(
        dsn, credentials, secured.access, lambda _registry_id: other_policy, transport
    )
    other_runtime.confirm(
        other.id, command(other_runtime.offer(other.id, actor, uuid4())), actor, uuid4()
    )
    assert other_runtime.thread is not None
    other_runtime.thread.join(10)
    assert other_runtime.qualification(other.id, actor, uuid4()).runtime_eligible
    assert runtime.qualification(row.id, actor, uuid4()).runtime_eligible and transport.sent == 2
    other_runtime.close()
    with psycopg.connect(dsn) as c:
        assert c.execute("SELECT count(*) FROM platform_model_governance.policy").fetchone() == (0,)
    # Existing owner-bound Analyst path; explicit turn only, mandatory Business egress.
    grant_modeling(secured)
    modeling_role = next(r for r in secured.roles.list_roles() if r.code == "analyst-modeler")
    rules = tuple(
        p for p in secured.store.policy_snapshot().policies if p.role_id == modeling_role.id
    )
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        modeling_role.id,
        tuple(replace(p, id=uuid4()) for p in rules)
        + tuple(replace(p, id=uuid4(), environment="TEST") for p in rules),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    analyst = AnalystApplication(
        ModelingApplication(secured.access, ModelingService(PostgresBusinessRepository(dsn))),
        PostgresAnalystRepository(dsn),
    )
    with secured.access.authenticated("reader-token"):
        conversation = analyst.start(
            AnalystStart(
                name="Synthetic",
                goal="Synthetic facts",
                channel="web",
                idempotency_key="form-start",
            )
        )
        turn = analyst.send(
            conversation.id,
            AnalystMessageRequest(
                expected_conversation_revision=1,
                expected_business_revision=1,
                idempotency_key="form-message",
                text="Synthetic question",
            ),
        )
    egress.save(
        EgressPolicy(
            id=uuid4(),
            revision=1,
            scope="business",
            business_id=conversation.business_id,
            environment="TEST",
            destinations=(policy.destination.resource_id,),
            classifications=("Public",),
        ),
        expected=None,
        actor_id=actor.id,
        trace_id=uuid4(),
    )
    runtime.run_analyst(
        row.id,
        conversation.id,
        turn.id,
        actor,
        uuid4(),
        ProviderAnalystService(analyst.service, runtime.repository),
    )
    result = analyst.repository.turn(conversation.id, turn.id)
    assert isinstance(result, ProviderAnalystTurn)
    assert result.status == "questions" and transport.sent == 3
    assert result.job.provider_admission_id and result.evidence_kind == "synthetic_transport"
    row = forms.save(
        row.id,
        SaveConfiguration(
            configuration=form_configuration(row).model_copy(update={"name": "Next revision"}),
            expected_revision=row.revision,
        ),
        actor,
        uuid4(),
    )
    assert not runtime.qualification(row.id, actor, uuid4()).runtime_eligible
    # A9: authorization, not custodian identity, decides; admin holds no model menu.
    with pytest.raises(AccessDeniedError):
        runtime.qualification(row.id, Subject(secured.admin_id, SubjectKind.HUMAN), uuid4())
    grant(())
    with pytest.raises(AccessDeniedError):
        runtime.offer(row.id, actor, uuid4())
    grant((replace(menu, id=uuid4()),))
    for mode in ("invalid_key", "timeout", "unknown", "model_unsupported"):

        class Failure(SyntheticExecution):
            def run(self, admission, context, resolve, cancelled, failure_mode=mode):
                resolve()
                self.sent += 1
                if failure_mode == "invalid_key":
                    raise ProviderBoundaryError("provider_invalid_key", outcome_unknown=True)
                if failure_mode == "timeout":
                    raise TimeoutError()
                if failure_mode == "model_unsupported":
                    raise ProviderBoundaryError("provider_model_unsupported")
                raise RuntimeError("never expose upstream content")

        failed_transport = Failure()
        runtime.transport = failed_transport
        failed = runtime.confirm(
            row.id, command(runtime.offer(row.id, actor, uuid4())), actor, uuid4()
        )
        assert runtime.thread is not None
        runtime.thread.join(10)
        observed = runtime.qualification(row.id, actor, uuid4())
        assert observed.test is not None
        definite = mode == "model_unsupported"
        assert observed.test.id == failed.id
        assert observed.test.status == ("blocked" if definite else "unknown")
        assert (
            observed.diagnostic_code == ("provider_rejected" if definite else mode)
            and not observed.runtime_eligible
            and failed_transport.sent == 1
        )
        runtime.qualification(row.id, actor, uuid4())
        assert failed_transport.sent == 1
    if encrypted:
        from test_encrypted_credentials import verify_replace_revoke_and_legacy

        row = verify_replace_revoke_and_legacy(
            credentials, metadata, forms, runtime, row, actor, dsn
        )
    metadata.disable(row.id, row.revision, "Synthetic disable", actor, uuid4())
    with pytest.raises(CredentialError):
        runtime.offer(row.id, actor, uuid4())
    assert not runtime.qualification(row.id, actor, uuid4()).runtime_eligible
    runtime.close()
