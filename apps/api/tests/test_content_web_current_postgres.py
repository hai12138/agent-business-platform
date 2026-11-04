"""Explicit current-local SQL verification; each test rolls back its own additive schema/data."""

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict

from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.content.domain import ContentError
from agent_platform_api.content.service import INSTALLATION, ContentService
from agent_platform_api.content.web_capture import CaptureWebSource, WebCaptureService
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.content_repository import PostgresContentRepository

_dsn = None
PROPOSAL = Path(__file__).resolve().parents[3] / "migrations/proposals"


def configure_current_database(dsn):
    target = conninfo_to_dict(dsn)
    assert target["host"] == "localhost" and target["dbname"] == "local_acceptance_platform"
    global _dsn
    _dsn = dsn


@pytest.fixture
def pg():
    if _dsn is None:
        pytest.skip("explicit current-local rollback runner required")
    with platform_connection(_dsn) as c:
        c.execute("SET LOCAL lock_timeout='3s'; SET LOCAL statement_timeout='15s'")
        assert c.execute("SELECT to_regclass('platform_content.web_origin')").fetchone() == (None,)
        c.execute((PROPOSAL / "content_web_sources.up.sql").read_text())
        owner = c.execute(
            "SELECT actor_id FROM platform_content.configured_generation "
            "ORDER BY created_at DESC LIMIT 1"
        ).fetchone()[0]
        repo = PostgresContentRepository(_dsn)
        content = ContentService(repo, Mock())
        content.require = Mock()
        actor = Subject(owner, SubjectKind.HUMAN)
        data = "<h1>报修网页</h1><p>由调度人员转交给处理人。</p>".encode()
        fetch = Mock(return_value=data)
        body = CaptureWebSource(
            url="https://localhost:19443/l04-source.html",
            name="网页说明",
            environment="TEST",
            idempotency_key=uuid4(),
        )
        f = SimpleNamespace(
            c=c,
            repo=repo,
            content=content,
            actor=actor,
            body=body,
            data=data,
            fetch=fetch,
            service=WebCaptureService(content, fetch),
        )
        try:
            yield f
            c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            c.rollback()


def test_actual_file_receipt_origin_and_same_key_recovery(pg):
    result = pg.service.capture(pg.body, pg.actor, uuid4())
    assert pg.repo.read_bytes(result.resource_id) == pg.data
    assert pg.repo.file(result.resource_id).media_type == "text/html"
    origin = pg.service.origin(result.resource_id, pg.actor, uuid4())
    assert origin.url == pg.body.url and origin.file_id == result.resource_id
    fresh = WebCaptureService(pg.content, pg.fetch)
    assert fresh.capture(pg.body, pg.actor, uuid4()) == result
    assert pg.fetch.call_count == 1
    assert (
        pg.repo.receipt(pg.actor.id, "file.create", INSTALLATION, pg.body.idempotency_key) == result
    )
    with pg.c.transaction():
        with pytest.raises(psycopg.errors.RaiseException, match="web_sources_retained"):
            pg.c.execute((PROPOSAL / "content_web_sources.down.sql").read_text())
        raise psycopg.Rollback()


def test_same_key_changed_url_is_conflict_before_network(pg):
    pg.service.capture(pg.body, pg.actor, uuid4())
    with pytest.raises(ContentError, match="idempotency_conflict"):
        pg.service.capture(
            pg.body.model_copy(update={"url": "https://localhost:19443/changed"}), pg.actor, uuid4()
        )
    assert pg.fetch.call_count == 1


def test_revocation_after_fetch_does_not_store_source(pg):
    pg.content.require.side_effect = [None, ContentError("revoked")]
    with pytest.raises(ContentError, match="revoked"):
        pg.service.capture(pg.body, pg.actor, uuid4())
    assert pg.fetch.call_count == 1
    assert (
        pg.repo.receipt(pg.actor.id, "file.create", INSTALLATION, pg.body.idempotency_key) is None
    )
    assert pg.c.execute("SELECT count(*) FROM platform_content.web_origin").fetchone() == (0,)


def test_empty_script_only_page_is_not_a_saved_source(pg):
    pg.fetch.return_value = b"<script>hidden</script>"
    with pytest.raises(ContentError, match="text_unavailable"):
        pg.service.capture(pg.body, pg.actor, uuid4())
    assert pg.c.execute("SELECT count(*) FROM platform_content.web_origin").fetchone() == (0,)
