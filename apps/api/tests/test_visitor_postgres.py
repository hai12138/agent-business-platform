"""Visitor storage: migration 0150 up/down/up, the system visitor user, listings."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import psycopg
import pytest
from test_access_postgres import DSN
from test_access_postgres import database as database  # noqa: F401  (fixture)

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.persistence.access_facts import PostgresPrincipalDirectory
from agent_platform_api.persistence.access_repository import PostgresAccessRepository
from agent_platform_api.persistence.migrations import MIGRATION_ROOT
from agent_platform_api.visitor.repository import PostgresVisitorRepository

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(DSN is None, reason="isolated DB required"),
]

UP = (MIGRATION_ROOT / "0150_visitor_access.up.sql").read_text(encoding="utf-8")
DOWN = (MIGRATION_ROOT / "0150_visitor_access.down.sql").read_text(encoding="utf-8")
UP_0151 = (MIGRATION_ROOT / "0151_knowledge_public.up.sql").read_text(encoding="utf-8")
DOWN_0151 = (MIGRATION_ROOT / "0151_knowledge_public.down.sql").read_text(encoding="utf-8")
STUB = (
    "CREATE SCHEMA IF NOT EXISTS platform_content;"
    " CREATE TABLE IF NOT EXISTS platform_content.asset ("
    " id uuid PRIMARY KEY, disabled boolean NOT NULL DEFAULT false);"
    " CREATE TABLE IF NOT EXISTS platform_content.source (asset_id uuid, file_id uuid);"
)


@pytest.fixture
def visitor_database(database: str):  # noqa: F811
    with psycopg.connect(database, autocommit=True) as connection:
        connection.execute(STUB)
        connection.execute(UP)
    yield database
    with psycopg.connect(database, autocommit=True) as connection:
        connection.execute("DROP SCHEMA IF EXISTS platform_visitor CASCADE")
        connection.execute("DROP SCHEMA IF EXISTS platform_content CASCADE")


def test_migration_up_down_up_and_down_refuses_while_visitors_exist(visitor_database: str) -> None:
    dsn = visitor_database
    repository = PostgresVisitorRepository(dsn)
    tenant = uuid4()
    repository.touch(uuid4(), tenant, "a" * 64)
    with psycopg.connect(dsn, autocommit=True) as connection:
        with pytest.raises(psycopg.errors.RaiseException, match="visitor records exist"):
            connection.execute(DOWN)
        connection.execute("DELETE FROM platform_visitor.visitors")
        system = repository.system_user(tenant)
        connection.execute(DOWN)
        assert connection.execute("SELECT to_regclass('platform_visitor.visitors')").fetchone() == (
            None,
        )
        assert (
            connection.execute(
                "SELECT 1 FROM platform_identity.platform_users WHERE id = %s", (system,)
            ).fetchone()
            is None
        )
        connection.execute(UP)
        assert connection.execute("SELECT count(*) FROM platform_visitor.visitors").fetchone() == (
            0,
        )


def test_system_user_is_unique_per_tenant_listed_nowhere_and_cannot_authenticate(
    visitor_database: str,
) -> None:
    dsn = visitor_database
    repository = PostgresVisitorRepository(dsn)
    tenant, other = uuid4(), uuid4()
    first = repository.system_user(tenant)
    assert repository.system_user(tenant) == first
    assert repository.system_user(other) != first
    assert repository.system_user_tenant(first) == tenant
    listed = {user.id for user in PostgresAccessRepository(dsn).users()}
    assert first not in listed
    with psycopg.connect(dsn) as connection:
        bindings = connection.execute(
            "SELECT count(*) FROM platform_identity.identity_bindings WHERE platform_user_id = %s",
            (first,),
        ).fetchone()
        assert bindings == (0,)
    principal = PostgresPrincipalDirectory(dsn).principal(Subject(id=first, kind=SubjectKind.HUMAN))
    assert principal.enabled and principal.facts_complete
    assert principal.tenant_ids == (tenant,)
    assert not principal.platform_roles and not principal.business_roles


def test_conversation_mapping_is_per_visitor_and_link(visitor_database: str) -> None:
    repository = PostgresVisitorRepository(visitor_database)
    tenant, visitor, stranger, link = uuid4(), uuid4(), uuid4(), uuid4()
    for who in (visitor, stranger):
        repository.touch(who, tenant, "b" * 64)
    conversation = uuid4()
    repository.link_conversation(visitor, conversation, link)
    assert repository.owns(visitor, conversation, link)
    assert not repository.owns(stranger, conversation, link)
    assert not repository.owns(visitor, conversation, uuid4())
    assert not repository.owns(visitor, uuid4(), link)
    assert datetime.now(UTC)


def test_public_flag_is_per_knowledge_base_and_cleared_or_disabled_bases_are_not_public(
    visitor_database: str,
) -> None:
    from agent_platform_api.persistence.content_repository import PostgresContentRepository

    repository = PostgresContentRepository(visitor_database)
    first, second = uuid4(), uuid4()
    assert repository.public_assets((first,)) == frozenset()  # before 0151
    with psycopg.connect(visitor_database, autocommit=True) as connection:
        connection.execute(UP_0151)
        connection.execute(
            "INSERT INTO platform_content.asset (id) VALUES (%s), (%s)", (first, second)
        )
    assert repository.public_assets((first, second)) == frozenset()
    repository.set_public(first, True)
    assert repository.public_assets((first, second)) == {first}
    repository.set_public(first, False)
    assert repository.public_assets((first, second)) == frozenset()
    repository.set_public(second, True)
    with psycopg.connect(visitor_database, autocommit=True) as connection:
        connection.execute(
            "UPDATE platform_content.asset SET disabled = true WHERE id = %s", (second,)
        )
    assert repository.public_assets((second,)) == frozenset()


def test_knowledge_public_migration_down_refuses_while_a_base_is_public(
    visitor_database: str,
) -> None:
    from agent_platform_api.persistence.content_repository import PostgresContentRepository

    repository = PostgresContentRepository(visitor_database)
    asset = uuid4()
    with psycopg.connect(visitor_database, autocommit=True) as connection:
        connection.execute(UP_0151)
        connection.execute("INSERT INTO platform_content.asset (id) VALUES (%s)", (asset,))
        repository.set_public(asset, True)
        with pytest.raises(psycopg.errors.RaiseException, match="public knowledge bases exist"):
            connection.execute(DOWN_0151)
        repository.set_public(asset, False)
        connection.execute(DOWN_0151)
        assert connection.execute(
            "SELECT to_regclass('platform_content.asset_public')"
        ).fetchone() == (None,)


def test_system_visitor_may_only_read_public_knowledge_and_its_source_files(
    visitor_database: str,
) -> None:
    from agent_platform_api.persistence.content_repository import PostgresContentRepository

    content = PostgresContentRepository(visitor_database)
    visitors = PostgresVisitorRepository(visitor_database)
    system, person = visitors.system_user(uuid4()), uuid4()
    public, private, file_id, private_file = uuid4(), uuid4(), uuid4(), uuid4()
    with psycopg.connect(visitor_database, autocommit=True) as connection:
        connection.execute(UP_0151)
        connection.execute(
            "INSERT INTO platform_content.asset (id) VALUES (%s), (%s)", (public, private)
        )
        connection.execute(
            "INSERT INTO platform_content.source (asset_id, file_id) VALUES (%s, %s), (%s, %s)",
            (public, file_id, private, private_file),
        )
    content.set_public(public, True)
    assert content.visitor_may(person, "knowledge_asset", "read", public) is None
    for action in ("read", "retrieve"):
        assert content.visitor_may(system, "knowledge_asset", action, public) is True
        assert content.visitor_may(system, "knowledge_asset", action, private) is False
    for action in ("ingest", "update", "publish", "disable", "create"):
        assert content.visitor_may(system, "knowledge_asset", action, public) is False
    assert content.visitor_may(system, "file", "read", file_id) is True
    assert content.visitor_may(system, "file", "read", private_file) is False
    assert content.visitor_may(system, "file", "create", file_id) is False
    assert content.visitor_may(system, "data_egress_policy", "read", public) is False
    assert content.visitor_may(system, "knowledge_asset", "read", None) is False
    content.set_public(public, False)
    assert content.visitor_may(system, "knowledge_asset", "retrieve", public) is False
    assert content.visitor_may(system, "file", "read", file_id) is False
