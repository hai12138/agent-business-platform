"""Real owned PostgreSQL repository tests; no API/engine/permission-admission claim."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from hashlib import sha256
from uuid import UUID, uuid4

import psycopg
import pytest
from test_access_http import SecuredHttp
from test_access_http import secured as secured
from test_access_postgres import DSN
from test_access_postgres import database as database

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.authorization.errors import AccessDeniedError
from agent_platform_api.content.domain import (
    ContentError,
    SourceRecord,
    Upload,
    digest,
)
from agent_platform_api.content.service import INSTALLATION, ContentService
from agent_platform_api.persistence.content_migrations import ContentMigrationRunner
from agent_platform_api.persistence.content_repository import PostgresContentRepository

pytestmark = [pytest.mark.integration, pytest.mark.skipif(DSN is None, reason="owned PG required")]


@dataclass
class ContentDatabase:
    dsn: str
    repository: PostgresContentRepository
    actor: UUID
    secured: SecuredHttp

    def seed(self) -> tuple[UUID, UUID, UUID]:
        repo = self.repository
        file_id, asset_id, intent_id, event = uuid4(), uuid4(), uuid4(), uuid4()
        data = "original\r\n中文\n".encode()
        with repo.transaction():
            event = repo.event("file.created", file_id, self.actor, uuid4())
            repo.store_file(
                file_id,
                self.actor,
                "TEST",
                "source.txt",
                "text/plain",
                data,
                sha256(data).hexdigest(),
                uuid4(),
                event,
                67108864,
            )
            event = repo.event("knowledge_asset.created", asset_id, self.actor, uuid4())
            source = SourceRecord(
                id=uuid4(),
                file_id=file_id,
                sha256=sha256(data).hexdigest(),
                position=0,
                label="Original",
            )
            asset = repo.save_asset(
                asset_id,
                self.actor,
                "TEST",
                1,
                "Independent knowledge",
                "",
                "test capture",
                uuid4(),
                event,
                (source,),
            )
            event = repo.event("knowledge_processing.blocked", asset_id, self.actor, uuid4())
            repo.capture(intent_id, uuid4(), asset, self.actor, uuid4(), event)
        return file_id, asset_id, intent_id


@pytest.fixture
def content_database(database: str, secured: SecuredHttp) -> Iterator[ContentDatabase]:
    runner = ContentMigrationRunner(database)
    runner.up()
    try:
        yield ContentDatabase(
            database, PostgresContentRepository(database), secured.reader_id, secured
        )
    finally:
        runner.down()


def test_original_bytes_and_blocked_generation_survive_repository_recreation(
    content_database: ContentDatabase,
) -> None:
    f, a, i = content_database.seed()
    repo = PostgresContentRepository(content_database.dsn)
    assert repo.read_bytes(f) == "original\r\n中文\n".encode()
    assert repo.file(f).sha256 == sha256(repo.read_bytes(f)).hexdigest()
    value = repo.intent(a, i)
    assert value.state == "blocked" and value.attempt == 0
    assert value.current and not value.published and not value.runtime_eligible
    assert value.generation.input_digest == digest(
        [s.model_dump(mode="json") for s in value.generation.sources]
    )
    assert value.blockers == (
        "engine_not_admitted",
        "model_not_admitted",
        "processing_configuration_missing",
    )
    assert value.generation.sources[0].file_id == f
    with psycopg.connect(content_database.dsn) as connection:
        assert connection.execute("SELECT to_regclass('platform_content.chunk')").fetchone() == (
            None,
        )
        assert connection.execute(
            "SELECT to_regclass('platform_content.normalized_source')"
        ).fetchone() == (None,)


def test_revised_draft_preserves_generation_sources_and_marks_old_intent_noncurrent(
    content_database: ContentDatabase,
) -> None:
    _, a, i = content_database.seed()
    repo = content_database.repository
    original = repo.intent(a, i)
    with repo.transaction():
        event = repo.event("knowledge_asset.revised", a, content_database.actor, uuid4())
        repo.save_asset(
            a, content_database.actor, "TEST", 2, "Changed", "", "remove source", uuid4(), event, ()
        )
    current = repo.intent(a, i)
    assert current.generation == original.generation
    assert current.current_revision == 2 and not current.current
    assert not repo.asset(a).sources and len(repo.asset(a, 1).sources) == 1


@pytest.mark.parametrize(
    "table,column,value",
    [
        ("file", "name", "modified"),
        ("asset_revision", "name", "modified"),
        ("source", "label", "modified"),
        ("generation", "input_digest", "0" * 64),
        ("intent", "state", "complete"),
        ("outbox", "payload", "{}"),
    ],
)
def test_immutable_facts_reject_late_mutation(
    content_database: ContentDatabase, table: str, column: str, value: str
) -> None:
    content_database.seed()
    from psycopg import sql

    with pytest.raises(psycopg.Error), psycopg.connect(content_database.dsn) as connection:
        connection.execute(
            sql.SQL("UPDATE {} SET {}=%s").format(
                sql.Identifier("platform_content", table), sql.Identifier(column)
            ),
            (value,),
        )


def test_source_cannot_be_added_to_already_committed_revision(
    content_database: ContentDatabase,
) -> None:
    _, a, _ = content_database.seed()
    repo = content_database.repository
    f = uuid4()
    with repo.transaction():
        event = repo.event("file.created", f, content_database.actor, uuid4())
        repo.store_file(
            f,
            content_database.actor,
            "TEST",
            "late.txt",
            "text/plain",
            b"late",
            sha256(b"late").hexdigest(),
            uuid4(),
            event,
            67108864,
        )
    with (
        pytest.raises(psycopg.Error, match="sealed source revision"),
        psycopg.connect(content_database.dsn) as connection,
    ):
        connection.execute(
            "INSERT INTO platform_content.source"
            "(id,asset_id,revision,position,file_id,sha256,label) "
            "VALUES (%s,%s,1,1,%s,%s,'late source')",
            (uuid4(), a, f, content_database.repository.file(f).sha256),
        )
    assert len(content_database.repository.asset(a).sources) == 1


def test_file_disable_retains_bytes_and_repository_history(
    content_database: ContentDatabase,
) -> None:
    f, a, i = content_database.seed()
    repo = content_database.repository
    original = repo.intent(a, i)
    data = repo.read_bytes(f)
    with repo.transaction():
        event = repo.event("file.disable", f, content_database.actor, uuid4())
        repo.disable("file", f, event)
    assert repo.file(f).disabled and repo.read_bytes(f) == data
    assert repo.intent(a, i).generation == original.generation
    with pytest.raises(psycopg.Error), psycopg.connect(content_database.dsn) as connection:
        connection.execute("DELETE FROM platform_content.file WHERE id=%s", (f,))


def test_atomic_receipt_conflict_and_actor_separation(content_database: ContentDatabase) -> None:
    f, _, _ = content_database.seed()
    repo, actor, key = content_database.repository, content_database.actor, uuid4()
    with repo.transaction():
        event = repo.event("file.created", f, actor, uuid4())
        receipt = repo.accept(
            actor, "file.create", INSTALLATION, key, f, f, "TEST", "a" * 64, event
        )
    assert repo.receipt(actor, "file.create", INSTALLATION, key, "a" * 64) == receipt
    with pytest.raises(ContentError, match="idempotency_conflict"):
        repo.receipt(actor, "file.create", INSTALLATION, key, "b" * 64)
    assert repo.receipt(content_database.secured.admin_id, "file.create", INSTALLATION, key) is None
    with pytest.raises(psycopg.Error), psycopg.connect(content_database.dsn) as connection:
        connection.execute(
            "UPDATE platform_content.command_receipt SET request_digest=%s", ("0" * 64,)
        )


def test_quota_race_serializes_and_rolls_back_event_for_rejected_upload(
    content_database: ContentDatabase,
) -> None:
    repo, actor = content_database.repository, content_database.actor

    def upload() -> bool:
        try:
            with repo.transaction():
                identity = uuid4()
                event = repo.event("file.created", identity, actor, uuid4())
                repo.store_file(
                    identity,
                    actor,
                    "TEST",
                    "one.txt",
                    "text/plain",
                    b"1234",
                    sha256(b"1234").hexdigest(),
                    uuid4(),
                    event,
                    4,
                )
            return True
        except ContentError as error:
            assert error.code == "content_capacity_exceeded"
            return False

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(lambda _: upload(), range(2))) == [False, True]
    with psycopg.connect(content_database.dsn) as connection:
        assert connection.execute("SELECT count(*) FROM platform_content.file").fetchone() == (1,)
        assert connection.execute(
            "SELECT original_bytes FROM platform_content.capacity"
        ).fetchone() == (4,)
        assert connection.execute("SELECT count(*) FROM platform_content.outbox").fetchone() == (1,)


def test_transaction_crash_keeps_no_partial_file_event_or_quota(
    content_database: ContentDatabase,
) -> None:
    repo, actor = content_database.repository, content_database.actor
    with pytest.raises(RuntimeError, match="simulated interrupted operation"), repo.transaction():
        identity = uuid4()
        event = repo.event("file.created", identity, actor, uuid4())
        repo.store_file(
            identity,
            actor,
            "TEST",
            "one.txt",
            "text/plain",
            b"x",
            sha256(b"x").hexdigest(),
            uuid4(),
            event,
            10,
        )
        raise RuntimeError("simulated interrupted operation")
    with psycopg.connect(content_database.dsn) as connection:
        for table in ("file", "outbox", "command_receipt"):
            from psycopg import sql

            assert connection.execute(
                sql.SQL("SELECT count(*) FROM {}").format(sql.Identifier("platform_content", table))
            ).fetchone() == (0,)
        assert connection.execute(
            "SELECT original_bytes FROM platform_content.capacity"
        ).fetchone() == (0,)


def test_unregistered_content_authority_stays_denied_even_for_bootstrap_admin(
    content_database: ContentDatabase,
) -> None:
    service = ContentService(content_database.repository, content_database.secured.access)
    body = Upload(
        name="test.txt",
        environment="TEST",
        media_type="text/plain",
        content_base64="eA==",
        idempotency_key=uuid4(),
    )
    for actor in (content_database.secured.admin_id, content_database.actor):
        with pytest.raises(AccessDeniedError):
            service.upload(body, Subject(actor, SubjectKind.HUMAN), uuid4())
    with pytest.raises(AccessDeniedError):
        service.capabilities(Subject(uuid4(), SubjectKind.SERVICE))


def test_generation_and_receipt_are_atomic_and_cannot_claim_engine_completion(
    content_database: ContentDatabase,
) -> None:
    _, a, i = content_database.seed()
    with pytest.raises(psycopg.Error), psycopg.connect(content_database.dsn) as connection:
        connection.execute(
            "UPDATE platform_content.intent SET state='queued',attempt=1 WHERE id=%s", (i,)
        )
    assert content_database.repository.intent(a, i).state == "blocked"


def test_down_rejects_unknown_dependents_atomically(content_database: ContentDatabase) -> None:
    with psycopg.connect(content_database.dsn) as connection:
        connection.execute(
            "CREATE VIEW public.content_test_dependency AS SELECT id FROM platform_content.intent"
        )
    try:
        with pytest.raises(psycopg.Error):
            ContentMigrationRunner(content_database.dsn).down()
        with psycopg.connect(content_database.dsn) as connection:
            assert connection.execute(
                "SELECT to_regclass('platform_content.intent')"
            ).fetchone() == ("platform_content.intent",)
    finally:
        with psycopg.connect(content_database.dsn) as connection:
            connection.execute("DROP VIEW public.content_test_dependency")
