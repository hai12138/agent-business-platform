import json
import os
import subprocess
import sys
from collections.abc import Iterator
from uuid import UUID, uuid4

import pytest
from test_access_http import SecuredHttp, access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_capability_database_provider import external_database as external_database
from test_capability_database_provider import external_database_endpoint
from test_capability_discovery import discovery_database as discovery_database
from test_integration_registry import integration_database as integration_database

from agent_platform_api.authorization.domain import (
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
)
from agent_platform_api.integrations.configuration import PgBinding
from agent_platform_api.integrations.registry import IntegrationRegistry
from agent_platform_api.main import create_app
from agent_platform_api.persistence.discovery_job_migrations import DiscoveryJobMigrationRunner
from agent_platform_api.persistence.discovery_job_repository import PostgresDiscoveryJobRepository
from agent_platform_api.persistence.discovery_repository import PostgresDiscoveryRepository
from agent_platform_api.persistence.integration_repository import PostgresIntegrationRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture
def discovery_job_database(discovery_database: str) -> Iterator[str]:
    runner = DiscoveryJobMigrationRunner(discovery_database)
    runner.up()
    try:
        yield discovery_database
    finally:
        runner.down()


@pytest.mark.parametrize(
    "scenario",
    ["completed", "revoked", "disabled_source", "missing_credential", "revoked_after_observation"],
)
def test_authenticated_database_discovery_is_queued_and_worker_reads_only_reviewed_metadata(
    secured: SecuredHttp,
    discovery_job_database: str,
    external_database: tuple[str, str],
    monkeypatch: pytest.MonkeyPatch,
    scenario: str,
) -> None:
    dsn = discovery_job_database
    sources = IntegrationRegistry(PostgresIntegrationRepository(dsn))
    source = sources.create_source(
        name="Database metadata fixture",
        kind="postgresql",
        actor_id=secured.admin_id,
        trace_id=uuid4(),
    )
    database_name, role = external_database
    credential = uuid4()
    host, port = external_database_endpoint()
    binding = PgBinding(
        id=uuid4(),
        revision=1,
        source_id=source.id,
        environment="TEST",
        host=host,
        port=port,
        database=database_name,
        username=role,
        credential_ref=credential,
        approved_addresses=("127.0.0.1",),
        schema_name="public",
        table_name="inventory",
        columns=("sku", "available"),
    )
    sources.bind(binding, actor_id=secured.admin_id, trace_id=uuid4())
    monkeypatch.setenv("S4_DISCOVERY_JOB_PASSWORD", "s4-provider-test-only")
    monkeypatch.setenv("PLATFORM_DATABASE_URL", dsn)
    monkeypatch.setenv("PLATFORM_CAPABILITY_RUNTIME", "enabled")
    monkeypatch.setenv(
        "PLATFORM_INTEGRATION_SETTINGS",
        json.dumps(
            {
                "credentials": [
                    {
                        "id": str(credential),
                        "environment": "TEST",
                        "kind": "database_password",
                        "variable": "S4_DISCOVERY_JOB_PASSWORD",
                    }
                ],
                "network_permits": [
                    {
                        "source_id": str(source.id),
                        "environment": "TEST",
                        "host": host,
                        "port": port,
                        "database": database_name,
                        "addresses": ["127.0.0.1"],
                    }
                ],
            }
        ),
    )
    app = create_app(access_application=secured.access)
    path = "/v1/data-sources/" + str(source.id) + "/discovery/postgresql"
    body = {"request_id": str(uuid4()), "binding_id": str(binding.id), "binding_revision": 1}
    headers = bearer("reader-token")
    assert access_request(app, "POST", path, body, headers)[0] == 403
    assert PostgresDiscoveryJobRepository(dsn).pending() == ()
    manager = secured.roles.create_role(code="metadata-reader", name="Metadata reader")
    secured.roles.assign_user(manager.id, secured.reader_id)
    secured.store.replace_role_policies(
        PermissionDomain.PLATFORM,
        manager.id,
        tuple(
            PermissionPolicy(
                uuid4(),
                manager.id,
                PermissionDomain.PLATFORM,
                action,
                resource,
                DecisionEffect.ALLOW,
                environment="TEST",
            )
            for action, resource in (
                ("discover", "data_source"),
                ("read", "data_source"),
                ("create", "enterprise_capability"),
            )
        ),
        expected_version=secured.store.policy_snapshot().version,
        actor_id=secured.admin_id,
    )
    status, queued = access_request(app, "POST", path, body, headers)
    assert status == 202 and isinstance(queued, dict), queued
    assert queued["state"] == "queued" and queued["actor"]["id"] == str(secured.reader_id)
    assert PostgresDiscoveryRepository(dsn).history(source.id) == ()
    assert access_request(app, "POST", path, body, headers) == (202, queued)
    from agent_platform_api.authorization.domain import Subject, SubjectKind
    from agent_platform_api.capability.errors import CapabilityConflict
    from agent_platform_api.integrations.discovery_jobs import DiscoveryJob

    repository = PostgresDiscoveryJobRepository(dsn)
    with pytest.raises(CapabilityConflict):
        repository.save(
            DiscoveryJob.model_validate(queued).model_copy(
                update={
                    "revision": 2,
                    "state": "running",
                    "actor": Subject(secured.admin_id, SubjectKind.HUMAN),
                }
            ),
            1,
        )
    assert (
        access_request(app, "POST", path, {**body, "password": "forbidden-client-secret"}, headers)[
            0
        ]
        == 422
    )
    other_binding = binding.model_copy(update={"id": uuid4()})
    sources.bind(other_binding, actor_id=secured.admin_id, trace_id=uuid4())
    assert (
        access_request(app, "POST", path, {**body, "binding_id": str(other_binding.id)}, headers)[0]
        == 409
    )
    if scenario == "revoked":
        secured.store.replace_role_policies(
            PermissionDomain.PLATFORM,
            manager.id,
            (),
            expected_version=secured.store.policy_snapshot().version,
            actor_id=secured.admin_id,
        )
    if scenario == "disabled_source":
        sources.disable_source(
            source.id, source.revision, actor_id=secured.admin_id, trace_id=uuid4()
        )
    if scenario == "missing_credential":
        monkeypatch.delenv("S4_DISCOVERY_JOB_PASSWORD")
    if scenario == "revoked_after_observation":
        from agent_platform_api.capability.composition import build_capability_services
        from agent_platform_api.capability.contracts import ProviderReference
        from agent_platform_api.capability.discovery import DatabaseMetadata
        from agent_platform_api.integrations.discovery_jobs import DatabaseDiscoveryJobs
        from agent_platform_api.integrations.settings import read_integration_settings

        settings = read_integration_settings()
        assert settings is not None
        services = build_capability_services(dsn, settings)

        class RevokeAfterActualRead:
            def require_database_metadata(self, reference: ProviderReference) -> None:
                services.providers.require_database_metadata(reference)

            def discover_database(
                self, reference: ProviderReference, environment: str
            ) -> DatabaseMetadata:
                observed = services.providers.discover_database(reference, environment)
                secured.store.replace_role_policies(
                    PermissionDomain.PLATFORM,
                    manager.id,
                    (),
                    expected_version=secured.store.policy_snapshot().version,
                    actor_id=secured.admin_id,
                )
                return observed

        jobs = DatabaseDiscoveryJobs(
            repository, services.discovery, services.runtime.authority, RevokeAfterActualRead()
        )
        assert jobs.run_once()[0].state == "rejected"
    else:
        completed = subprocess.run(
            [sys.executable, "-m", "agent_platform_api.integrations.discovery_worker"],
            env={**os.environ, "PYTHONPATH": "apps/api"},
            capture_output=True,
            text=True,
            timeout=30,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
    job_id = UUID(queued["id"])
    job = PostgresDiscoveryJobRepository(dsn).get(job_id)
    if scenario != "completed":
        assert job.state == ("failed" if scenario == "missing_credential" else "rejected")
        assert job.result_id is None and PostgresDiscoveryRepository(dsn).history(source.id) == ()
        assert PostgresDiscoveryJobRepository(dsn).pending() == ()
        from agent_platform_api.capability.service import CapabilityRegistry
        from agent_platform_api.persistence.capability_repository import (
            PostgresCapabilityRepository,
        )

        assert CapabilityRegistry(PostgresCapabilityRepository(dsn)).list() == ()
        if scenario in ("revoked", "revoked_after_observation"):
            assert not secured.store.list_audits()[-1].allowed
        return
    assert job.state == "completed" and job.result_id is not None
    (run,) = PostgresDiscoveryRepository(dsn).history(source.id)
    assert run.id == job.result_id and run.metadata is not None
    assert [(column.name, column.data_type) for column in run.metadata.columns] == [
        ("sku", "text"),
        ("available", "integer"),
    ]
    assert "sample-001" not in run.model_dump_json()
    assert (
        "s4-provider-test-only" not in completed.stdout + completed.stderr + job.model_dump_json()
    )
    job_path = "/v1/data-sources/" + str(source.id) + "/discovery/jobs/" + str(job.id)
    assert access_request(app, "GET", job_path, headers=headers) == (
        200,
        job.model_dump(mode="json"),
    )
    repeated = subprocess.run(
        [sys.executable, "-m", "agent_platform_api.integrations.discovery_worker"],
        env={**os.environ, "PYTHONPATH": "apps/api"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert repeated.returncode == 0 and repeated.stdout == ""
    assert PostgresDiscoveryRepository(dsn).history(source.id) == (run,)
    from agent_platform_api.events.delivery import EventDispatcher
    from agent_platform_api.events.journal import EventJournalConsumer
    from agent_platform_api.persistence.delivery_migrations import DeliveryMigrationRunner
    from agent_platform_api.persistence.delivery_repository import PostgresDeliveryRepository
    from agent_platform_api.persistence.journal_migrations import JournalMigrationRunner
    from agent_platform_api.persistence.journal_repository import PostgresEventJournalRepository

    delivery_migration, journal_migration = (
        DeliveryMigrationRunner(dsn),
        JournalMigrationRunner(dsn),
    )
    delivery_migration.up()
    journal_migration.up()
    try:
        journal = PostgresEventJournalRepository(dsn)
        dispatcher = EventDispatcher(
            PostgresDeliveryRepository(dsn), (EventJournalConsumer(journal),)
        )
        subscription = dispatcher.register(
            consumer="platform-event-journal",
            version=1,
            stream="discovery_jobs",
            actor_id=secured.reader_id,
            trace_id=uuid4(),
            start_policy="replay_existing",
        )
        assert dispatcher.scan(subscription.id) == 3
        for _ in range(3):
            assert dispatcher.dispatch_one(subscription.id) is not None
        assert [event.payload["state"] for event in journal.events()] == [
            "queued",
            "running",
            "completed",
        ]
    finally:
        journal_migration.down()
        delivery_migration.down()
    import psycopg

    migration = DiscoveryJobMigrationRunner(dsn)
    migration.up()
    with psycopg.connect(dsn) as connection:
        connection.execute(
            "CREATE TABLE public.s4_discovery_job_reference "
            "(id uuid REFERENCES platform_discovery_job.jobs(id))"
        )
        connection.execute("INSERT INTO public.s4_discovery_job_reference VALUES (%s)", (job.id,))
    try:
        with pytest.raises(psycopg.errors.DependentObjectsStillExist):
            migration.down()
        assert repository.get(job.id) == job
        assert [event.state for event in repository.events(job.id)] == [
            "queued",
            "running",
            "completed",
        ]
    finally:
        with psycopg.connect(dsn) as connection:
            connection.execute("DROP TABLE public.s4_discovery_job_reference")
    migration.down()
    migration.up()
    assert repository.pending() == ()
    assert PostgresDiscoveryRepository(dsn).history(source.id) == (run,)
