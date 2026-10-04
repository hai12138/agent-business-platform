"""Explicit synthetic recovery probe; no HTTP/engine/production registration.

Seed only the validated dedicated fixture DB. Check is read-only and may target only
the separately created s6_content_restore DB in the same isolated fixture server.
Container/volume ownership verification and restart/restore are external operator steps.
"""

import argparse
import json
import os
from hashlib import sha256
from uuid import uuid4

import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from test_access_postgres import validated_test_dsn

from agent_platform_api.content.domain import SourceRecord
from agent_platform_api.identity.service import IdentityService
from agent_platform_api.persistence.access_migrations import AccessMigrationRunner
from agent_platform_api.persistence.content_migrations import ContentMigrationRunner
from agent_platform_api.persistence.content_repository import PostgresContentRepository
from agent_platform_api.persistence.identity_repository import PostgresIdentityRepository
from agent_platform_api.persistence.migrations import MigrationRunner, OrganizationMigrationRunner
from agent_platform_api.persistence.role_migrations import RoleMigrationRunner

PAYLOAD = "Retained original\r\n中文 e\u0301\n".encode()


def seed(dsn: str) -> None:
    for runner in (
        MigrationRunner(dsn),
        OrganizationMigrationRunner(dsn),
        RoleMigrationRunner(dsn),
        AccessMigrationRunner(dsn),
        ContentMigrationRunner(dsn),
    ):
        runner.up()
    actor = IdentityService(PostgresIdentityRepository(dsn)).create_platform_user().id
    repository = PostgresContentRepository(dsn)
    f, a, i, key = uuid4(), uuid4(), uuid4(), uuid4()
    with repository.transaction():
        event = repository.event("file.created", f, actor, uuid4())
        file = repository.store_file(
            f,
            actor,
            "TEST",
            "recovery.txt",
            "text/plain",
            PAYLOAD,
            sha256(PAYLOAD).hexdigest(),
            uuid4(),
            event,
            67108864,
        )
        event = repository.event("knowledge_asset.created", a, actor, uuid4())
        source = SourceRecord(
            id=uuid4(), file_id=f, sha256=file.sha256, label="Retained", position=0
        )
        asset = repository.save_asset(
            a, actor, "TEST", 1, "Recovery fixture", "", "test only", uuid4(), event, (source,)
        )
        event = repository.event("knowledge_processing.blocked", a, actor, uuid4())
        repository.capture(i, uuid4(), asset, actor, uuid4(), event)
        repository.accept(actor, "knowledge_asset.ingest", a, key, a, i, "TEST", "a" * 64, event, 1)


def check(dsn: str) -> dict[str, object]:
    repository = PostgresContentRepository(dsn)
    with psycopg.connect(dsn) as connection:
        row = connection.execute(
            "SELECT id,asset_id,actor_id FROM platform_content.intent"
        ).fetchone()
        assert row is not None
        i, a, actor = row
        receipt = connection.execute(
            "SELECT idempotency_key,event_id FROM platform_content.command_receipt "
            "WHERE target_id=%s",
            (i,),
        ).fetchone()
        assert receipt is not None
        assert connection.execute("SELECT count(*) FROM platform_content.intent").fetchone() == (1,)
        assert connection.execute("SELECT initialized FROM platform_access.state").fetchone() == (
            False,
        )
        assert connection.execute("SELECT count(*) FROM platform_content.outbox").fetchone() == (3,)
        assert connection.execute(
            "SELECT original_bytes FROM platform_content.capacity"
        ).fetchone() == (len(PAYLOAD),)
    intent = repository.intent(a, i)
    f = intent.generation.sources[0].file_id
    assert repository.read_bytes(f) == PAYLOAD
    assert repository.file(f).sha256 == sha256(PAYLOAD).hexdigest()
    assert intent.state == "blocked" and not intent.runtime_eligible and not intent.published
    assert repository.receipt(actor, "knowledge_asset.ingest", a, receipt[0]) is not None
    assert repository.receipt(uuid4(), "knowledge_asset.ingest", a, receipt[0]) is None
    return {
        "file": str(f),
        "asset": str(a),
        "intent": str(i),
        "generation": str(intent.generation.id),
        "source": str(intent.generation.sources[0].id),
        "receipt": str(receipt[0]),
        "event": str(receipt[1]),
        "actor": str(actor),
        "sha256": sha256(PAYLOAD).hexdigest(),
        "state": intent.state,
        "byte_length": len(PAYLOAD),
        "permission_initialized": False,
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("seed", "check"))
    parser.add_argument("--restored", action="store_true")
    args = parser.parse_args()
    connection_string = validated_test_dsn(os.environ["S1_TEST_DATABASE_URL"])
    if args.restored:
        if args.mode != "check":
            raise ValueError("restore probe is read-only")
        values = conninfo_to_dict(connection_string)
        values["dbname"] = "s6_content_restore"
        connection_string = make_conninfo("", **values)
    if args.mode == "seed":
        seed(connection_string)
    print(json.dumps(check(connection_string), sort_keys=True))
