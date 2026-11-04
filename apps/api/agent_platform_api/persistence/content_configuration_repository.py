"""Additive immutable capture; trusted persistence, not an admission entry point."""

from pathlib import Path
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.content.configuration import (
    ConfiguredGeneration,
    LocalKnowledgeConfiguration,
)
from agent_platform_api.content.domain import AssetRecord, ContentError, digest

from .connection import platform_connection
from .content_repository import PostgresContentRepository
from .migrations import MIGRATION_ROOT


class ConfigurationMigrationRunner:
    def __init__(self, dsn: str, root: Path = MIGRATION_ROOT) -> None:
        self.dsn, self.root = dsn, root

    def up(self) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / "0054_content_configured_generation.up.sql").read_text(
                    encoding="utf-8"
                )
            )

    def down(self) -> None:
        with psycopg.connect(self.dsn) as connection:
            connection.execute(
                (self.root / "0054_content_configured_generation.down.sql").read_text(
                    encoding="utf-8"
                )
            )


class PostgresConfigurationRepository:
    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.content = PostgresContentRepository(dsn)

    def generation(self, identity: UUID) -> ConfiguredGeneration:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT g.*,c.configuration FROM platform_content.configured_generation g "
                "JOIN platform_content.configuration_snapshot c "
                "ON (c.id,c.revision,c.digest)="
                "(g.configuration_id,g.configuration_revision,g.configuration_digest) "
                "WHERE g.id=%s",
                (identity,),
            ).fetchone()
            if row is None:
                raise ContentError("configured_generation_not_found", 404)
            count = row.pop("source_count")
            configuration_id = row.pop("configuration_id")
            configuration_revision = row.pop("configuration_revision")
            sources = self.content.sources(row["asset_id"], row["source_revision"])
            result = ConfiguredGeneration.model_validate({**row, "sources": sources})
            if (
                len(sources) != count
                or result.configuration.id != configuration_id
                or result.configuration.revision != configuration_revision
                or result.source_digest != digest([s.model_dump(mode="json") for s in sources])
                or result.configuration_digest != result.configuration.reference().sha256
            ):
                raise ContentError("configured_generation_integrity_conflict")
            return result

    def receipt(self, actor: UUID, asset: UUID, key: UUID) -> ConfiguredGeneration | None:
        with platform_connection(self.dsn) as connection:
            row = connection.execute(
                "SELECT id FROM platform_content.configured_generation "
                "WHERE actor_id=%s AND asset_id=%s AND idempotency_key=%s",
                (actor, asset, key),
            ).fetchone()
            return None if row is None else self.generation(row[0])

    def page(
        self, asset: UUID, revision: int, limit: int, offset: int
    ) -> tuple[tuple[ConfiguredGeneration, ...], int | None]:
        if not 1 <= limit <= 50 or not 0 <= offset <= 100000:
            raise ContentError("invalid_configuration_page", 422)
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT id FROM platform_content.configured_generation "
                "WHERE asset_id=%s AND source_revision=%s ORDER BY created_at,id "
                "LIMIT %s OFFSET %s", (asset, revision, limit + 1, offset),
            ).fetchall()
        return (
            tuple(self.generation(row[0]) for row in rows[:limit]),
            offset + limit if len(rows) > limit else None,
        )

    def capture(
        self,
        asset: AssetRecord,
        configuration: LocalKnowledgeConfiguration,
        actor: UUID,
        trace: UUID,
        key: UUID,
        request_digest: str,
    ) -> ConfiguredGeneration:
        with platform_connection(self.dsn) as connection:
            reference = configuration.reference()
            connection.execute(
                "INSERT INTO platform_content.configuration_snapshot "
                "(id,revision,digest,configuration) "
                "VALUES (%s,%s,%s,%s) ON CONFLICT (id,revision) DO NOTHING",
                (
                    reference.id,
                    reference.revision,
                    reference.sha256,
                    Jsonb(configuration.model_dump(mode="json")),
                ),
            )
            saved = connection.execute(
                "SELECT digest FROM platform_content.configuration_snapshot "
                "WHERE id=%s AND revision=%s",
                (reference.id, reference.revision),
            ).fetchone()
            if saved is None or saved[0] != reference.sha256:
                raise ContentError("knowledge_configuration_revision_conflict")
            identity = uuid4()
            event = self.content.event("knowledge_configuration.captured", asset.id, actor, trace)
            connection.execute(
                "INSERT INTO platform_content.configured_generation "
                "(id,asset_id,source_revision,source_count,source_digest,"
                "configuration_id,configuration_revision,"
                "configuration_digest,actor_id,trace_id,idempotency_key,request_digest,event_id) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    identity,
                    asset.id,
                    asset.selected_revision,
                    len(asset.sources),
                    digest([s.model_dump(mode="json") for s in asset.sources]),
                    reference.id,
                    reference.revision,
                    reference.sha256,
                    actor,
                    trace,
                    key,
                    request_digest,
                    event,
                ),
            )
            return self.generation(identity)
