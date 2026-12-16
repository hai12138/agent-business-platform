# ruff: noqa: E501
"""Deleting an agent is an append-only marker: hidden from lists, refused while in use, nothing new after."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN

from agent_platform_api.agent.assembly import AgentAssemblyService
from agent_platform_api.agent.domain import AgentConfiguration
from agent_platform_api.agent.errors import AgentError
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.agent_repository import PostgresAgentRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository

ROOT = Path(__file__).resolve().parents[3]
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]


@pytest.fixture(scope="module")
def database() -> Iterator[str]:
    """The whole migration chain on a throw-away database of the scratch server."""
    assert DSN is not None
    name = "abp_agent_delete_" + uuid4().hex[:8]
    dsn = DSN.rsplit("/", 1)[0] + "/" + name
    with psycopg.connect(DSN, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
    sys.path.insert(0, str(ROOT))
    try:
        from tools.deploy.migrate import migrate

        migrate(dsn, out=lambda _line: None)
        with psycopg.connect(dsn) as connection:
            connection.execute(
                "INSERT INTO platform_organization.organizations (id,name,code,status,created_at,updated_at) "
                "VALUES ('11111111-1111-4111-8111-111111111111','Test tenant','test-tenant','enabled',now(),now()) "
                "ON CONFLICT DO NOTHING"
            )
        yield dsn
    finally:
        with psycopg.connect(DSN, autocommit=True) as admin:
            admin.execute(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)')


class Authority:
    """Stands in for the platform authority: a subject in `denied` is refused every action."""

    def __init__(self) -> None:
        self.denied: set[object] = set()

    def require_platform(self, subject: Subject, *_args: object) -> None:
        if subject.id in self.denied:
            raise AccessDeniedError()


def configuration(name: str) -> AgentConfiguration:
    return AgentConfiguration(
        name=name,
        instruction="Help with the selected capability.",
        model_policy=ResourceReference(resource_id=uuid4(), version="test-model-policy/1"),
    )


@pytest.fixture
def scene(database: str) -> SimpleNamespace:
    identities = IdentityService(PostgresIdentityRepository(database))
    actor = Subject(identities.create_platform_user().id, SubjectKind.HUMAN)
    authority = Authority()
    repository = PostgresAgentRepository(database)
    service = AgentAssemblyService(repository, SimpleNamespace(authority=authority))  # type: ignore[arg-type]
    created = repository.create(configuration("Helper"), actor.id, uuid4())
    return SimpleNamespace(
        dsn=database,
        actor=actor,
        authority=authority,
        repository=repository,
        service=service,
        agent=created,
        other=identities.create_platform_user().id,
    )


def bind(dsn: str, user: object, agent_id: object, *, state: str = "active") -> object:
    identifier = uuid4()
    with psycopg.connect(dsn) as connection:
        connection.execute(
            "INSERT INTO platform_channel_wechat.bindings (id,platform_user_id,ilink_bot_id,ilink_user_id,"
            "base_url,token_ciphertext,token_nonce,token_key_id,current_agent_id,state,unbound_at) "
            "VALUES (%s,%s,'bot','user','https://example.invalid',%s,%s,%s,%s,%s,%s)",
            (
                identifier,
                user,
                b"cipher",
                b"0" * 12,
                uuid4(),
                agent_id,
                state,
                None if state == "active" else "2026-12-15T00:00:00Z",
            ),
        )
    return identifier


def test_delete_hides_the_agent_from_lists_but_keeps_its_history(scene: SimpleNamespace) -> None:
    agent = scene.agent
    assert agent.id in {a.id for a in scene.repository.list_agents(100, 0)}
    scene.service.delete(agent.id, subject=scene.actor, trace_id=uuid4())
    assert agent.id not in {a.id for a in scene.repository.list_agents(100, 0)}
    assert scene.repository.get(agent.id) == agent
    assert scene.repository.deleted(agent.id)
    assert [e.operation for e in scene.repository.events(agent.id)][-1] == "agent.deleted"
    assert len(scene.repository.history(agent.id)) == 1
    scene.service.delete(agent.id, subject=scene.actor, trace_id=uuid4())  # idempotent


def test_a_deleted_agent_gains_nothing_new(scene: SimpleNamespace) -> None:
    scene.service.delete(scene.agent.id, subject=scene.actor, trace_id=uuid4())
    with pytest.raises(AgentError, match="agent_deleted"):
        scene.service.update(
            scene.agent.id, 1, configuration("Renamed"), subject=scene.actor, trace_id=uuid4()
        )
    with pytest.raises(AgentError, match="agent_deleted"):
        scene.service.freeze(scene.agent.id, 1, subject=scene.actor, trace_id=uuid4())
    with pytest.raises(psycopg.errors.CheckViolation):
        scene.repository.update(scene.agent.id, 1, configuration("Direct"), scene.actor.id, uuid4())
    with pytest.raises(psycopg.errors.CheckViolation):
        bind(scene.dsn, scene.other, scene.agent.id)


def test_an_agent_in_use_is_refused_with_where_it_is_used(scene: SimpleNamespace) -> None:
    binding = bind(scene.dsn, scene.other, scene.agent.id)
    usages = scene.service.usages(scene.agent.id, subject=scene.actor, trace_id=uuid4())
    assert [u.kind for u in usages] == ["wechat_binding"] and "ClawBot" in usages[0].label
    with pytest.raises(AgentError, match="agent_in_use"):
        scene.service.delete(scene.agent.id, subject=scene.actor, trace_id=uuid4())
    assert not scene.repository.deleted(scene.agent.id)
    with psycopg.connect(scene.dsn) as connection:
        connection.execute(
            "UPDATE platform_channel_wechat.bindings SET state='unbound',unbound_at=now() WHERE id=%s",
            (binding,),
        )
    assert scene.service.usages(scene.agent.id, subject=scene.actor, trace_id=uuid4()) == ()
    scene.service.delete(scene.agent.id, subject=scene.actor, trace_id=uuid4())
    assert scene.repository.deleted(scene.agent.id)


def test_deleting_needs_the_update_authority(scene: SimpleNamespace) -> None:
    scene.authority.denied.add(scene.actor.id)
    with pytest.raises(AccessDeniedError):
        scene.service.delete(scene.agent.id, subject=scene.actor, trace_id=uuid4())
    assert not scene.repository.deleted(scene.agent.id)


def test_the_deletion_marker_cannot_be_changed(scene: SimpleNamespace) -> None:
    scene.service.delete(scene.agent.id, subject=scene.actor, trace_id=uuid4())
    with psycopg.connect(scene.dsn) as connection, pytest.raises(psycopg.errors.Error):
        connection.execute(
            "DELETE FROM platform_agent.deletions WHERE agent_id=%s", (scene.agent.id,)
        )
