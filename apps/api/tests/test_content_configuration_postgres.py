"""Owned PostgreSQL + real application composition; external IdP is a fixture double."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_http import access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_content_configuration import configuration_fixture
from test_content_http import Scenario
from test_content_http import scenario as scenario
from test_content_persistence import ContentDatabase

from agent_platform_api import main
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.configuration import (
    CaptureConfiguredGeneration,
    LocalKnowledgeConfiguration,
)
from agent_platform_api.content.configuration_service import ConfiguredGenerationService
from agent_platform_api.content.domain import (
    ContentError,
    DisableAsset,
    DisableFile,
    Source,
    UpdateAsset,
)
from agent_platform_api.content.service import ContentService
from agent_platform_api.knowledge_engine.domain import (
    KnowledgeEngineError,
    RetrievalInput,
    UnavailableKnowledgeEngine,
)
from agent_platform_api.persistence.content_configuration_repository import (
    ConfigurationMigrationRunner,
    PostgresConfigurationRepository,
)
from agent_platform_api.persistence.content_repository import PostgresContentRepository

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@dataclass
class Fixture:
    scenario: Scenario
    content: ContentService
    service: ConfiguredGenerationService
    configuration: LocalKnowledgeConfiguration
    actor: Subject
    file: UUID
    asset: UUID
    old_intent: UUID

    def body(self) -> CaptureConfiguredGeneration:
        return CaptureConfiguredGeneration(
            expected_revision=1,
            configuration=self.configuration.reference(),
            idempotency_key=uuid4(),
        )

    def rebuild(
        self, configurations: tuple[LocalKnowledgeConfiguration, ...]
    ) -> ConfiguredGenerationService:
        return ConfiguredGenerationService(
            self.content, PostgresConfigurationRepository(self.scenario.dsn), configurations
        )


@pytest.fixture
def configured(scenario: Scenario) -> Iterator[Fixture]:
    migration = ConfigurationMigrationRunner(scenario.dsn)
    migration.up()
    try:
        repo = PostgresContentRepository(scenario.dsn)
        file, asset, intent = ContentDatabase(
            scenario.dsn, repo, scenario.secured.reader_id, scenario.secured
        ).seed()
        scenario.grant(scenario.rules)
        actor = Subject(id=scenario.secured.reader_id, kind=SubjectKind.HUMAN)
        content = ContentService(repo, scenario.secured.access)
        profile = configuration_fixture()
        yield Fixture(
            scenario,
            content,
            ConfiguredGenerationService(
                content, PostgresConfigurationRepository(scenario.dsn), (profile,)
            ),
            profile,
            actor,
            file,
            asset,
            intent,
        )
    finally:
        migration.down()


def test_exact_capture_reconstruction_preserves_old_intent_and_all_gates(
    configured: Fixture,
) -> None:
    f = configured
    old = f.content.intent(f.asset, f.old_intent, f.actor, uuid4())
    result = f.service.capture(f.asset, f.body(), f.actor, uuid4())
    restored = f.rebuild((f.configuration,)).read(f.asset, result.id, f.actor, uuid4())
    assert restored == result
    assert result.id != old.generation.id and result.sources == old.generation.sources
    assert result.configuration.reference().sha256 == result.configuration_digest
    assert result.state == "blocked" and result.attempt == 0
    assert not result.published and not result.runtime_eligible
    assert f.content.intent(f.asset, f.old_intent, f.actor, uuid4()) == old
    decision = f.service.admission(f.asset, result.id, f.actor, uuid4())
    assert not decision.allowed and "engine_not_admitted" in decision.blockers
    with psycopg.connect(f.scenario.dsn) as connection:
        payload = connection.execute(
            "SELECT payload FROM platform_content.outbox WHERE id=%s", (result.event_id,)
        ).fetchone()
    assert payload is not None
    assert set(payload[0]) == {"schema", "id", "operation", "resource_id", "actor_id", "trace_id"}


def test_concurrent_duplicate_capture_converges_and_conflicting_key_rejects(
    configured: Fixture,
) -> None:
    f = configured
    body = f.body()
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(
            pool.map(lambda _: f.service.capture(f.asset, body, f.actor, uuid4()), range(2))
        )
    assert results[0] == results[1]
    with psycopg.connect(f.scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_content.configured_generation"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM platform_content.outbox "
            "WHERE payload->>'operation'='knowledge_configuration.captured'"
        ).fetchone() == (1,)
    changed = body.model_copy(update={"expected_revision": 2})
    with pytest.raises(ContentError, match="idempotency_conflict"):
        f.service.capture(f.asset, changed, f.actor, uuid4())


def test_removed_configuration_preserves_receipt_but_never_admits(configured: Fixture) -> None:
    f = configured
    body = f.body()
    accepted = f.service.capture(f.asset, body, f.actor, uuid4())
    removed = f.rebuild(())
    assert removed.receipt(f.asset, body.idempotency_key, f.actor, uuid4()) == accepted
    assert removed.capture(f.asset, body, f.actor, uuid4()) == accepted
    assert (
        "knowledge_configuration_unavailable"
        in removed.admission(f.asset, accepted.id, f.actor, uuid4()).blockers
    )
    with pytest.raises(ContentError, match="unavailable"):
        removed.capture(f.asset, f.body(), f.actor, uuid4())


def test_changed_configuration_requires_distinct_capture_and_drift_blocks(
    configured: Fixture,
) -> None:
    f = configured
    original = f.service.capture(f.asset, f.body(), f.actor, uuid4())
    payload = f.configuration.model_dump(mode="json")
    payload["embedding"]["revision"] = 2
    drifted = LocalKnowledgeConfiguration.model_validate(payload)
    drift_service = f.rebuild((drifted,))
    assert (
        "knowledge_configuration_digest_conflict"
        in drift_service.admission(f.asset, original.id, f.actor, uuid4()).blockers
    )
    changed_body = CaptureConfiguredGeneration(
        expected_revision=1, configuration=drifted.reference(), idempotency_key=uuid4()
    )
    with pytest.raises(ContentError, match="revision_conflict"):
        drift_service.capture(f.asset, changed_body, f.actor, uuid4())
    payload["revision"] = 2
    revised = LocalKnowledgeConfiguration.model_validate(payload)
    service = f.rebuild((f.configuration, revised))
    next_body = CaptureConfiguredGeneration(
        expected_revision=1, configuration=revised.reference(), idempotency_key=uuid4()
    )
    updated = service.capture(f.asset, next_body, f.actor, uuid4())
    assert (
        updated.id != original.id and updated.configuration_digest != original.configuration_digest
    )
    assert service.read(f.asset, original.id, f.actor, uuid4()) == original
    assert not service.admission(f.asset, updated.id, f.actor, uuid4()).allowed


@pytest.mark.parametrize(
    "resource,action",
    [("knowledge_asset", "ingest"), ("knowledge_asset", "read"), ("file", "read")],
)
def test_current_revocation_denies_capture_replay_receipt_and_admission(
    configured: Fixture, resource: str, action: str
) -> None:
    f = configured
    body = f.body()
    accepted = f.service.capture(f.asset, body, f.actor, uuid4())
    f.scenario.grant(
        tuple(
            rule
            for rule in f.scenario.rules
            if (rule.resource_type, rule.action) != (resource, action)
        )
    )
    for operation in (
        lambda: f.service.capture(f.asset, body, f.actor, uuid4()),
        lambda: f.service.receipt(f.asset, body.idempotency_key, f.actor, uuid4()),
        lambda: f.service.admission(f.asset, accepted.id, f.actor, uuid4()),
    ):
        with pytest.raises(AccessDeniedError):
            operation()


def test_source_revision_change_preserves_history_without_current_admission(
    configured: Fixture,
) -> None:
    f = configured
    body = f.body()
    accepted = f.service.capture(f.asset, body, f.actor, uuid4())
    f.content.update(
        f.asset,
        UpdateAsset(
            expected_revision=1,
            name="new revision",
            sources=(Source(file_id=f.file, label="same bytes"),),
            reason="fixture revision",
            idempotency_key=uuid4(),
        ),
        f.actor,
        uuid4(),
    )
    assert f.service.capture(f.asset, body, f.actor, uuid4()) == accepted
    assert (
        "configured_generation_stale"
        in f.service.admission(f.asset, accepted.id, f.actor, uuid4()).blockers
    )
    with pytest.raises(ContentError, match="source_conflict"):
        f.service.capture(f.asset, f.body(), f.actor, uuid4())


@pytest.mark.parametrize("kind", ["asset", "file"])
def test_disable_preserves_rows_and_blocks_capture_or_admission(
    configured: Fixture, kind: str
) -> None:
    f = configured
    accepted = f.service.capture(f.asset, f.body(), f.actor, uuid4())
    if kind == "asset":
        f.content.disable(
            "knowledge_asset",
            f.asset,
            DisableAsset(expected_revision=1, reason="fixture", idempotency_key=uuid4()),
            f.actor,
            uuid4(),
        )
        assert (
            "knowledge_asset_disabled"
            in f.service.admission(f.asset, accepted.id, f.actor, uuid4()).blockers
        )
    else:
        f.content.disable(
            "file", f.file, DisableFile(reason="fixture", idempotency_key=uuid4()), f.actor, uuid4()
        )
        with pytest.raises(ContentError, match="source_unavailable"):
            f.service.read(f.asset, accepted.id, f.actor, uuid4())
    with pytest.raises(ContentError):
        f.service.capture(f.asset, f.body(), f.actor, uuid4())
    assert f.service.repository.generation(accepted.id) == accepted


def test_receipts_are_actor_scoped_and_service_principal_cannot_capture(
    configured: Fixture,
) -> None:
    f = configured
    accepted = f.service.capture(f.asset, f.body(), f.actor, uuid4())
    assert (
        f.service.repository.receipt(f.scenario.secured.admin_id, f.asset, accepted.idempotency_key)
        is None
    )
    with pytest.raises(AccessDeniedError):
        f.service.capture(
            f.asset, f.body(), Subject(id=f.actor.id, kind=SubjectKind.SERVICE), uuid4()
        )
    with pytest.raises(AccessDeniedError):
        f.service.receipt(
            f.asset,
            accepted.idempotency_key,
            Subject(id=f.scenario.secured.admin_id, kind=SubjectKind.HUMAN),
            uuid4(),
        )


def test_foreign_asset_generation_and_environment_mismatch_reject(configured: Fixture) -> None:
    f = configured
    accepted = f.service.capture(f.asset, f.body(), f.actor, uuid4())
    _, other_asset, _ = ContentDatabase(
        f.scenario.dsn, f.content.repository, f.actor.id, f.scenario.secured
    ).seed()
    with pytest.raises(ContentError, match="not_found"):
        f.service.read(other_asset, accepted.id, f.actor, uuid4())
    foreign = f.configuration.model_copy(update={"environment": "PROD"})
    body = CaptureConfiguredGeneration(
        expected_revision=1, configuration=foreign.reference(), idempotency_key=uuid4()
    )
    with pytest.raises(ContentError, match="environment_conflict"):
        f.rebuild((foreign,)).capture(f.asset, body, f.actor, uuid4())


def test_capture_rolls_back_event_and_receipt_together(
    configured: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = configured
    original = f.service.repository.generation

    def interrupted(identity: UUID) -> object:
        original(identity)
        raise RuntimeError("simulated interruption after insert")

    monkeypatch.setattr(f.service.repository, "generation", interrupted)
    with pytest.raises(RuntimeError, match="interruption"):
        f.service.capture(f.asset, f.body(), f.actor, uuid4())
    with psycopg.connect(f.scenario.dsn) as connection:
        assert connection.execute(
            "SELECT count(*) FROM platform_content.configuration_snapshot"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM platform_content.configured_generation"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM platform_content.outbox "
            "WHERE payload->>'operation'='knowledge_configuration.captured'"
        ).fetchone() == (0,)


def test_database_rejects_mutation_and_down_fails_on_unknown_dependents(
    configured: Fixture,
) -> None:
    f = configured
    accepted = f.service.capture(f.asset, f.body(), f.actor, uuid4())
    for statement in (
        "UPDATE platform_content.configured_generation SET state='blocked' WHERE id=%s",
        "DELETE FROM platform_content.configured_generation WHERE id=%s",
    ):
        with pytest.raises(psycopg.DatabaseError), psycopg.connect(f.scenario.dsn) as connection:
            connection.execute(statement, (accepted.id,))
    with psycopg.connect(f.scenario.dsn) as connection:
        connection.execute(
            "CREATE VIEW platform_content.configuration_fixture_dependency AS "
            "SELECT id FROM platform_content.configured_generation"
        )
    try:
        with pytest.raises(psycopg.DatabaseError):
            ConfigurationMigrationRunner(f.scenario.dsn).down()
        assert f.service.read(f.asset, accepted.id, f.actor, uuid4()) == accepted
    finally:
        with psycopg.connect(f.scenario.dsn) as connection:
            connection.execute("DROP VIEW platform_content.configuration_fixture_dependency")


def test_production_factory_composes_real_service_without_startup_io_or_engine_admission(
    configured: Fixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = configured
    monkeypatch.setenv("PLATFORM_DATABASE_URL", f.scenario.dsn)
    monkeypatch.setattr(
        main, "build_access_application_from_environment", lambda: f.scenario.secured.access
    )
    with monkeypatch.context() as startup:

        def no_startup_database(*args: object, **kwargs: object) -> None:
            pytest.fail("factory must not run startup database operations")

        startup.setattr(psycopg, "connect", no_startup_database)
        app = main.create_production_app(knowledge_configurations=(f.configuration,))
    service = app.state.configured_generation_service
    assert isinstance(service, ConfiguredGenerationService)
    accepted = service.capture(f.asset, f.body(), f.actor, uuid4())

    def never_engine(*args: object, **kwargs: object) -> None:
        pytest.fail("unadmitted metadata must stop before an engine call")

    monkeypatch.setattr(UnavailableKnowledgeEngine, "retrieve", never_engine)
    with pytest.raises(KnowledgeEngineError, match="configured_generation_not_admitted"):
        service.retrieve(
            f.asset,
            RetrievalInput(generation_id=accepted.id, query="do not send"),
            f.actor,
            uuid4(),
        )
    assert not service.admission(f.asset, accepted.id, f.actor, uuid4()).allowed
    status, capabilities = access_request(
        app, "GET", "/v1/content-capabilities", headers=bearer("reader-token")
    )
    assert status == 200 and isinstance(capabilities, dict)
    assert capabilities["processing_available"] is False
    assert capabilities["retrieval_available"] is False
    assert not any("configured-generation" in path for path in app.openapi()["paths"])
    empty = main.create_production_app().state.configured_generation_service
    with pytest.raises(ContentError, match="unavailable"):
        empty.capture(f.asset, f.body(), f.actor, uuid4())
    assert empty.receipt(f.asset, accepted.idempotency_key, f.actor, uuid4()) == accepted


def test_no_database_or_access_never_composes_configured_service(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PLATFORM_DATABASE_URL", raising=False)
    monkeypatch.setattr(main, "build_access_application_from_environment", lambda: None)
    app = main.create_production_app(knowledge_configurations=(configuration_fixture(),))
    assert not hasattr(app.state, "configured_generation_service")
    assert access_request(app, "GET", "/v1/content-capabilities")[0] == 503


def test_configuration_snapshot_is_immutable_and_revision_bound(configured: Fixture) -> None:
    f = configured
    accepted = f.service.capture(f.asset, f.body(), f.actor, uuid4())
    for statement in (
        "UPDATE platform_content.configuration_snapshot SET digest=digest WHERE id=%s",
        "DELETE FROM platform_content.configuration_snapshot WHERE id=%s",
    ):
        with pytest.raises(psycopg.DatabaseError), psycopg.connect(f.scenario.dsn) as connection:
            connection.execute(statement, (accepted.configuration.id,))
    assert f.service.read(f.asset, accepted.id, f.actor, uuid4()) == accepted
