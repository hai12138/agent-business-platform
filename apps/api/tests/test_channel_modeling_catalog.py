"""Actual PG Channel metadata admission; no synthetic Calendar/channel qualification."""

from collections.abc import Iterator
from dataclasses import replace
from uuid import UUID, uuid4

import pytest
from test_access_http import access_request, bearer
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database
from test_business_postgres import modeling_database as modeling_database
from test_business_v5_contract import bindings, legacy
from test_business_v5_http import author
from test_channel_domain import configuration
from test_channel_http import Scenario
from test_channel_http import scenario as scenario

from agent_platform_api.authorization.domain import DataScope, Subject, SubjectKind
from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.resources import ResourceResolver, UnavailableResourceCatalog
from agent_platform_api.events.context import event_context
from agent_platform_api.main import create_app
from agent_platform_api.notification_channels.domain import (
    CreateChannel,
    DisableChannel,
    PublishChannel,
    UpdateChannel,
)
from agent_platform_api.notification_channels.modeling_catalog import ChannelModelingResourceCatalog
from agent_platform_api.notification_channels.service import ChannelService
from agent_platform_api.persistence.channel_migrations import ChannelMigrationRunner
from agent_platform_api.persistence.channel_repository import PostgresChannelRepository
from agent_platform_api.persistence.plugin_migrations import PluginMigrationRunner

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


def publish(scenario: Scenario) -> UUID:
    subject = Subject(scenario.secured.reader_id, SubjectKind.HUMAN)
    created = scenario.service.command(
        "create",
        CreateChannel(configuration=configuration(), reason="Test", idempotency_key=uuid4()),
        subject,
        uuid4(),
    )
    scenario.service.command(
        "publish",
        PublishChannel(expected_revision=1, reason="Test", idempotency_key=uuid4()),
        subject,
        uuid4(),
        created.channel_id,
    )
    return created.channel_id


def catalog(scenario: Scenario) -> ChannelModelingResourceCatalog:
    return ChannelModelingResourceCatalog(UnavailableResourceCatalog(), scenario.service)


def test_exact_published_lookup_is_metadata_not_qualification(scenario: Scenario) -> None:
    identity, resources = publish(scenario), catalog(scenario)
    with event_context(actor_id=scenario.secured.reader_id, actor_kind="human", trace_id=uuid4()):
        value = resources.get_version(ResourceKind.CHANNEL, identity, "2")
        assert value and value.version == "2" and value.published and value.usable
        assert not value.validity_verified and not value.access_verified
        assert value.evidence_origin == "authoritative"
        assert resources.search(ResourceKind.CHANNEL, value.name.casefold()) == (value,)
        assert resources.get_version(ResourceKind.CHANNEL, identity, "1") is None  # draft
        assert resources.get_version(ResourceKind.CHANNEL, uuid4(), "2") is None
        for invalid in ("latest", "current", "02", "+2", "2 ", "0", "1000000001"):
            assert resources.get_version(ResourceKind.CHANNEL, identity, invalid) is None
        assert resources.get_version(ResourceKind.PLUGIN, identity, "2") is None


def test_new_draft_never_replaces_exact_published_name_or_digest(scenario: Scenario) -> None:
    identity, resources = publish(scenario), catalog(scenario)
    with event_context(actor_id=scenario.secured.reader_id, actor_kind="human", trace_id=uuid4()):
        before = resources.get_version(ResourceKind.CHANNEL, identity, "2")
        assert before
        scenario.service.command(
            "update",
            UpdateChannel(
                configuration=configuration().model_copy(
                    update={"name": "Unpublished replacement"}
                ),
                expected_revision=2,
                reason="Test",
                idempotency_key=uuid4(),
            ),
            Subject(scenario.secured.reader_id, SubjectKind.HUMAN),
            uuid4(),
            identity,
        )
        assert resources.get(ResourceKind.CHANNEL, identity) == before
        assert resources.search(ResourceKind.CHANNEL, before.name) == (before,)
        assert resources.search(ResourceKind.CHANNEL, "Unpublished replacement") == ()
        assert resources.get_version(ResourceKind.CHANNEL, identity, "3") is None
        restarted = ChannelModelingResourceCatalog(
            UnavailableResourceCatalog(),
            ChannelService(PostgresChannelRepository(scenario.dsn), scenario.secured.access),
        )
        assert restarted.get_version(ResourceKind.CHANNEL, identity, "2") == before


def test_current_disable_rejects_binding_but_preserves_version_identity(scenario: Scenario) -> None:
    identity, resources = publish(scenario), catalog(scenario)
    with event_context(actor_id=scenario.secured.reader_id, actor_kind="human", trace_id=uuid4()):
        before = resources.get_version(ResourceKind.CHANNEL, identity, "2")
        assert before
        scenario.service.command(
            "disable",
            DisableChannel(
                expected_revision=2,
                reason="Test",
                idempotency_key=uuid4(),
                disabled=True,
            ),
            Subject(scenario.secured.reader_id, SubjectKind.HUMAN),
            uuid4(),
            identity,
        )
        after = resources.get_version(ResourceKind.CHANNEL, identity, "2")
        assert after == before.model_copy(update={"usable": False})
        assert resources.search(ResourceKind.CHANNEL, "") == ()
        assert (
            ResourceResolver(resources).confirm(ResourceKind.CHANNEL, identity, "2").resource
            is None
        )


def test_missing_context_service_and_current_revocation_do_not_leak_metadata(
    scenario: Scenario,
) -> None:
    identity, resources = publish(scenario), catalog(scenario)
    assert resources.get_version(ResourceKind.CHANNEL, identity, "2") is None
    with event_context(actor_id=scenario.secured.reader_id, actor_kind="service", trace_id=uuid4()):
        assert resources.get(ResourceKind.CHANNEL, identity) is None
        assert resources.search(ResourceKind.CHANNEL, "") == ()
    with event_context(actor_id=scenario.secured.reader_id, actor_kind="human", trace_id=uuid4()):
        assert resources.get_version(ResourceKind.CHANNEL, identity, "2")
        scenario.grant(())
        assert resources.get_version(ResourceKind.CHANNEL, identity, "2") is None
        assert resources.get(ResourceKind.CHANNEL, identity) is None
        assert resources.search(ResourceKind.CHANNEL, "") == ()


def test_other_versioned_catalog_lookup_is_preserved(scenario: Scenario) -> None:
    from agent_platform_api.business.resources import RegistryResource, StaticResourceCatalog

    identity = uuid4()
    older = RegistryResource(id=identity, kind=ResourceKind.ROLE, name="Role", version="1")
    newer = older.model_copy(update={"version": "2"})
    base = StaticResourceCatalog((newer, older))
    resources = ChannelModelingResourceCatalog(base, scenario.service)
    assert resources.get_version(ResourceKind.ROLE, identity, "1") == base.resources[1]
    assert resources.get_version(ResourceKind.ROLE, identity, "3") is None


def test_resource_scoped_channel_read_cannot_enumerate_or_read_other_channel(
    scenario: Scenario,
) -> None:
    first, other = publish(scenario), publish(scenario)
    scenario.grant(
        tuple(
            replace(rule, scope=DataScope.EXPLICIT_RESOURCES, resource_ids=(first,))
            for rule in scenario.rules
        )
    )
    resources = catalog(scenario)
    with event_context(actor_id=scenario.secured.reader_id, actor_kind="human", trace_id=uuid4()):
        assert resources.get_version(ResourceKind.CHANNEL, first, "2")
        assert resources.get_version(ResourceKind.CHANNEL, other, "2") is None
        assert resources.search(ResourceKind.CHANNEL, "") == ()


@pytest.fixture
def channel_database(database: str) -> Iterator[str]:
    runner = ChannelMigrationRunner(database)
    runner.up()
    try:
        yield database
    finally:
        runner.down()


def test_business_http_resolves_channel_and_retains_execution_gate(
    scenario: Scenario,
    modeling_database: str,
    manifest_database: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    identity = publish(scenario)
    author(scenario.secured, modeling_database)
    monkeypatch.setenv("PLATFORM_DATABASE_URL", scenario.dsn)
    app, headers = create_app(access_application=scenario.secured.access), bearer("reader-token")
    status, created = access_request(
        app, "POST", "/v1/businesses", {"blueprint": legacy().model_dump(mode="json")}, headers
    )
    assert status == 201 and isinstance(created, dict)
    base = "/v1/businesses/" + created["id"]
    status, found = access_request(app, "GET", base + "/resources/channel", headers=headers)
    assert status == 200 and isinstance(found, dict)
    assert [(r["id"], r["version"]) for r in found["candidates"]] == [(str(identity), "2")]
    config = bindings()
    config["bindings"][0]["channel"] = {"resource_id": str(identity), "version": "2"}
    config["bindings"][0]["parameters"] = []
    status, proposal = access_request(
        app,
        "POST",
        base + "/proposals",
        {
            "expected_revision": 1,
            "interview": {
                "statement": "Use exact local Channel; execution remains unqualified",
                "operations": [{"kind": "set_plugin_runtime", "value": config}],
            },
        },
        headers,
    )
    assert status == 201 and isinstance(proposal, dict)
    assert (
        access_request(
            app,
            "POST",
            base + "/proposals/" + proposal["id"] + "/confirm",
            {"expected_revision": 1},
            headers,
        )[0]
        == 200
    )
    status, ready = access_request(app, "GET", base + "/readiness", headers=headers)
    assert status == 200 and isinstance(ready, dict) and not ready["test_ready"]
    facts = {f["key"]: f["state"] for f in ready["facts"]}
    prefix = "plugin_runtime/" + config["bindings"][0]["id"]
    assert facts[prefix + "/channel"] == "Ready"
    assert facts["plugin_runtime/qualification"] == "MissingDependency"
    assert access_request(app, "POST", base + "/versions", {"expected_revision": 2}, headers) == (
        422,
        {"code": "test_ready_required"},
    )
    scenario.grant(())
    status, denied = access_request(app, "GET", base + "/resources/channel", headers=headers)
    assert status == 200 and isinstance(denied, dict) and denied["candidates"] == []


@pytest.fixture
def manifest_database(database: str) -> Iterator[str]:
    runner = PluginMigrationRunner(database)
    runner.up()
    try:
        yield database
    finally:
        runner.down()
