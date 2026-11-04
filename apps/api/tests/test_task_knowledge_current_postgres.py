"""Current-service task evidence checks inside rollback-only transactions."""

from pathlib import Path
from uuid import uuid4

import psycopg
import pytest
from psycopg.conninfo import conninfo_to_dict
from test_task_knowledge import Fixture

from agent_platform_api.content.domain import digest
from agent_platform_api.events.context import event_context
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.content_repository import PostgresContentRepository
from agent_platform_api.persistence.task_knowledge import PostgresTaskKnowledge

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
        installed = c.execute("SELECT to_regclass('platform_runtime.knowledge_reads')").fetchone()[
            0
        ]
        if installed is None:
            c.execute((PROPOSAL / "task_knowledge_reads.up.sql").read_text())
        row = c.execute(
            "SELECT t.id,t.revision,t.node_id,i.id,i.business_id,i.version_id,i.applicant_id "
            "FROM platform_runtime.human_tasks t JOIN platform_runtime.instances i "
            "ON i.id=t.instance_id ORDER BY t.created_at DESC LIMIT 1"
        ).fetchone()
        f = Fixture()
        value = f.read()
        configuration = value.configuration.model_copy(
            update=dict(
                task_id=row[0],
                task_revision=row[1],
                node_id=row[2],
                instance_id=row[3],
                business_id=row[4],
                business_version_id=row[5],
            )
        )
        value = value.model_copy(
            update=dict(
                actor_id=row[6],
                configuration=configuration,
                configuration_digest=digest(configuration.model_dump(mode="json")),
            )
        )
        repo = PostgresTaskKnowledge(PostgresContentRepository(_dsn))
        try:
            yield c, repo, value, installed
            c.execute("SET CONSTRAINTS ALL IMMEDIATE")
        finally:
            c.rollback()


def test_atomic_evidence_and_original_receipt_without_task_changes(pg):
    c, repo, value, _ = pg
    before = c.execute(
        "SELECT to_jsonb(t) FROM platform_runtime.human_tasks t WHERE id=%s",
        (value.configuration.task_id,),
    ).fetchone()
    with event_context(actor_id=value.actor_id, actor_kind="human", trace_id=value.trace_id):
        repo.save(value)
    assert (
        repo.existing(value.configuration.task_id, value.actor_id, value.idempotency_key) == value
    )
    assert repo.existing(value.configuration.task_id, uuid4(), value.idempotency_key) is None
    assert (
        c.execute(
            "SELECT to_jsonb(t) FROM platform_runtime.human_tasks t WHERE id=%s",
            (value.configuration.task_id,),
        ).fetchone()
        == before
    )
    assert c.execute(
        "SELECT count(*) FROM platform_runtime.knowledge_reads k "
        "JOIN platform_content.outbox o ON o.id=k.event_id WHERE k.id=%s",
        (value.id,),
    ).fetchone() == (1,)
    for statement in [
        "UPDATE platform_runtime.knowledge_reads SET payload=payload WHERE id=%s",
        "DELETE FROM platform_runtime.knowledge_reads WHERE id=%s",
    ]:
        with c.transaction():
            with pytest.raises(psycopg.errors.RaiseException):
                c.execute(statement, (value.id,))
            raise psycopg.Rollback()
    with c.transaction():
        with pytest.raises(psycopg.errors.RaiseException, match="retained knowledge"):
            c.execute((PROPOSAL / "task_knowledge_reads.down.sql").read_text())
        raise psycopg.Rollback()


def test_source_guard_rolls_back_outbox_with_mismatched_task(pg):
    c, repo, value, _ = pg
    before = c.execute("SELECT count(*) FROM platform_content.outbox").fetchone()
    bad = value.configuration.model_copy(
        update={"task_revision": value.configuration.task_revision + 1}
    )
    value = value.model_copy(
        update={"configuration": bad, "configuration_digest": digest(bad.model_dump(mode="json"))}
    )
    with c.transaction():
        with pytest.raises(psycopg.errors.RaiseException, match="knowledge_read_source_mismatch"):
            repo.save(value)
        raise psycopg.Rollback()
    assert c.execute("SELECT count(*) FROM platform_content.outbox").fetchone() == before


def test_empty_schema_reversal_only_before_installation(pg):
    c, _, _, installed = pg
    if installed:
        pytest.skip("installed retained schema is not a rollback target")
    c.execute((PROPOSAL / "task_knowledge_reads.down.sql").read_text())
    assert c.execute("SELECT to_regclass('platform_runtime.knowledge_reads')").fetchone() == (None,)
