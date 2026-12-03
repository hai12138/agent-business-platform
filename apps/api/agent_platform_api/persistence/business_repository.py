from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.tenancy import creation_tenant, view_ids
from agent_platform_api.business.domain import (
    Blueprint,
    Business,
    ModelingEvent,
    ResourceKind,
    Revision,
)
from agent_platform_api.business.errors import BusinessNotFound, ModelingError, RevisionConflict
from agent_platform_api.business.proposals import Proposal
from agent_platform_api.business.readiness import DependencyImpact, references
from agent_platform_api.business.version import BusinessVersion, snapshot_hash
from agent_platform_api.request_scope import memoized

from .connection import platform_connection


class PostgresBusinessRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def business_tenant(self, business_id: UUID) -> UUID | None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                "SELECT tenant_id FROM platform_business.businesses WHERE id = %s", (business_id,)
            ).fetchone()
        return None if row is None else row[0]

    def list_businesses(
        self, limit: int = 100, offset: int = 0, kind: str = "process"
    ) -> tuple[Business, ...]:
        """Businesses of one definition kind; `offset` and `limit` count matching businesses."""
        with platform_connection(self._dsn) as connection:
            ids = [
                row[0]
                for row in connection.execute(
                    """SELECT id FROM platform_business.businesses
                       WHERE (%s::uuid[] IS NULL OR tenant_id = ANY(%s::uuid[]))
                       ORDER BY created_at, id""",
                    (view_ids(), view_ids()),
                ).fetchall()
            ]
        found: list[Business] = []
        skipped = 0
        for business_id in ids:
            business = self.get(business_id)
            if getattr(getattr(business, "blueprint", None), "kind", "process") != kind:
                continue
            if skipped < offset:
                skipped += 1
                continue
            found.append(business)
            if len(found) >= limit:
                break
        return tuple(found)

    def impact(self, kind: ResourceKind, resource_id: UUID) -> tuple[DependencyImpact, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT e.business_id, e.revision,
                          COALESCE(array_agg(DISTINCT v.id) FILTER (WHERE v.id IS NOT NULL),
                                   ARRAY[]::uuid[]) AS version_ids
                   FROM platform_business.dependency_edges e
                   LEFT JOIN platform_business.versions v
                     ON (v.business_id, v.revision) = (e.business_id, e.revision)
                   WHERE e.resource_kind = %s AND e.resource_id = %s
                   GROUP BY e.business_id, e.revision ORDER BY e.business_id, e.revision""",
                (kind.value, resource_id),
            ).fetchall()
            return tuple(DependencyImpact.model_validate(row) for row in rows)

    def store_version(self, version: BusinessVersion) -> None:
        with platform_connection(self._dsn) as connection:
            for dependency in version.dependencies:
                connection.execute(
                    "INSERT INTO platform_business.dependency_edges "
                    "(business_id,revision,resource_kind,resource_id,resource_version,path) "
                    "VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (
                        version.business_id,
                        version.revision,
                        dependency.kind,
                        dependency.resource_id,
                        dependency.version,
                        dependency.path,
                    ),
                )
            connection.execute(
                """INSERT INTO platform_business.versions
                   (id, business_id, revision, snapshot, hash)
                   VALUES (%s, %s, %s, %s, %s)""",
                (
                    version.id,
                    version.business_id,
                    version.revision,
                    Jsonb(version.model_dump(mode="json", exclude={"status"})),
                    version.integrity_hash,
                ),
            )
            connection.execute(
                """INSERT INTO platform_business.release_evidence (version_id, state)
                   VALUES (%s, %s)""",
                (version.id, "Frozen"),
            )
            event_id = uuid4()
            connection.execute(
                """INSERT INTO platform_business.audit
                   (id, business_id, actor_id, operation, revision,
                    before_revision, version_id, trace_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    event_id,
                    version.business_id,
                    version.actor_id,
                    "version.frozen",
                    version.revision,
                    version.revision,
                    version.id,
                    version.trace_id,
                ),
            )
            connection.execute(
                "INSERT INTO platform_business.outbox (id, event_type) VALUES (%s, %s)",
                (event_id, "version.frozen"),
            )

    def version(self, business_id: UUID, version_id: UUID) -> BusinessVersion:
        return memoized(
            ("business_version", self._dsn, business_id, version_id),
            lambda: self._version(business_id, version_id),
        )

    def _version(self, business_id: UUID, version_id: UUID) -> BusinessVersion:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """SELECT v.snapshot, v.hash, e.state FROM platform_business.versions v
                   JOIN platform_business.release_evidence e ON e.version_id = v.id
                   WHERE v.business_id = %s AND v.id = %s""",
                (business_id, version_id),
            ).fetchone()
            if row is None:
                raise BusinessNotFound("version_not_found")
            if snapshot_hash(row[0]) != row[1] or row[0]["integrity_hash"] != row[1]:
                raise ModelingError("version_integrity_conflict")
            return BusinessVersion.model_validate({**row[0], "status": row[2]})

    def versions(self, business_id: UUID) -> tuple[BusinessVersion, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(business_id)
            rows = connection.execute(
                """SELECT id FROM platform_business.versions
                   WHERE business_id = %s ORDER BY revision, id""",
                (business_id,),
            ).fetchall()
            return tuple(self.version(business_id, row[0]) for row in rows)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def store_proposal(self, proposal: Proposal) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """INSERT INTO platform_business.proposals
                   (id, business_id, base_revision, payload) VALUES (%s, %s, %s, %s)""",
                (
                    proposal.id,
                    proposal.business_id,
                    proposal.base_revision,
                    Jsonb(proposal.model_dump(mode="json")),
                ),
            )

    def get_proposal(self, business_id: UUID, proposal_id: UUID) -> Proposal:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """SELECT payload, status FROM platform_business.proposals
                   WHERE business_id = %s AND id = %s""",
                (business_id, proposal_id),
            ).fetchone()
            if row is None:
                raise BusinessNotFound("proposal_not_found")
            return Proposal.model_validate({**row[0], "status": row[1]})

    def confirm_proposal(self, business_id: UUID, proposal_id: UUID) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """UPDATE platform_business.proposals SET status = 'confirmed'
                   WHERE business_id = %s AND id = %s AND status = 'pending'""",
                (business_id, proposal_id),
            )

    def proposals(self, business_id: UUID) -> tuple[Proposal, ...]:
        with platform_connection(self._dsn) as connection:
            self.get(business_id)
            rows = connection.execute(
                "SELECT id FROM platform_business.proposals WHERE business_id = %s ORDER BY id",
                (business_id,),
            ).fetchall()
            return tuple(self.get_proposal(business_id, row[0]) for row in rows)

    def reject_proposal(
        self, business_id: UUID, proposal_id: UUID, actor_id: UUID, trace_id: UUID
    ) -> None:
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """UPDATE platform_business.proposals SET status = 'rejected'
                   WHERE business_id = %s AND id = %s AND status = 'pending' RETURNING id""",
                (business_id, proposal_id),
            ).fetchone()
            if row is None:
                raise ModelingError("proposal_closed")
            current = self.get(business_id)
            event_id = uuid4()
            connection.execute(
                """INSERT INTO platform_business.audit
                   (id, business_id, actor_id, operation, revision, before_revision, trace_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (
                    event_id,
                    business_id,
                    actor_id,
                    "proposal.rejected",
                    current.revision,
                    current.revision,
                    trace_id,
                ),
            )
            connection.execute(
                "INSERT INTO platform_business.outbox (id, event_type) VALUES (%s, %s)",
                (event_id, "proposal.rejected"),
            )

    def create(self, blueprint: Blueprint, actor_id: UUID, trace_id: UUID) -> Business:
        business_id, draft_id, event_id = uuid4(), uuid4(), uuid4()
        payload = Jsonb(blueprint.model_dump(mode="json"))
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_business.businesses (id, owner_id, tenant_id) "
                "VALUES (%s, %s, %s)",
                (business_id, actor_id, creation_tenant()),
            )
            connection.execute(
                """INSERT INTO platform_business.drafts (id, business_id, revision, blueprint)
                   VALUES (%s, %s, 1, %s)""",
                (draft_id, business_id, payload),
            )
            connection.execute(
                """INSERT INTO platform_business.revisions
                   (business_id, number, blueprint, actor_id, trace_id)
                   VALUES (%s, 1, %s, %s, %s)""",
                (business_id, payload, actor_id, trace_id),
            )
            connection.execute(
                """INSERT INTO platform_business.audit
                   (id, business_id, actor_id, operation, revision, trace_id)
                   VALUES (%s, %s, %s, %s, 1, %s)""",
                (event_id, business_id, actor_id, "business.created", trace_id),
            )
            connection.execute(
                "INSERT INTO platform_business.outbox (id, event_type) VALUES (%s, %s)",
                (event_id, "business.created"),
            )
            _dependencies(connection, business_id, 1, blueprint)
            return self.get(business_id)

    def get(self, business_id: UUID) -> Business:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                """SELECT b.id, b.owner_id, b.created_at, d.id AS draft_id, d.revision,
                          d.blueprint, d.updated_at
                   FROM platform_business.businesses b
                   JOIN platform_business.drafts d ON d.business_id = b.id WHERE b.id = %s""",
                (business_id,),
            ).fetchone()
            if row is None:
                raise BusinessNotFound("business_not_found")
            return Business.model_validate(row)

    def history(self, business_id: UUID) -> tuple[Revision, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            self.get(business_id)
            rows = connection.execute(
                """SELECT * FROM platform_business.revisions
                   WHERE business_id = %s ORDER BY number""",
                (business_id,),
            ).fetchall()
            return tuple(Revision.model_validate(row) for row in rows)

    def save(
        self,
        business_id: UUID,
        expected: int,
        blueprint: Blueprint,
        actor_id: UUID,
        trace_id: UUID,
        operation: str = "draft.saved",
    ) -> Business:
        payload, event_id = Jsonb(blueprint.model_dump(mode="json")), uuid4()
        with platform_connection(self._dsn) as connection:
            row = connection.execute(
                """UPDATE platform_business.drafts SET revision = revision + 1,
                   blueprint = %s, updated_at = clock_timestamp()
                   WHERE business_id = %s AND revision = %s RETURNING revision""",
                (payload, business_id, expected),
            ).fetchone()
            if row is None:
                raise RevisionConflict(expected, self.get(business_id).revision)
            revision = row[0]
            connection.execute(
                """INSERT INTO platform_business.revisions
                   (business_id, number, blueprint, actor_id, trace_id)
                   VALUES (%s, %s, %s, %s, %s)""",
                (business_id, revision, payload, actor_id, trace_id),
            )
            connection.execute(
                """INSERT INTO platform_business.audit
                   (id, business_id, actor_id, operation, revision, before_revision, trace_id)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (event_id, business_id, actor_id, operation, revision, expected, trace_id),
            )
            connection.execute(
                "INSERT INTO platform_business.outbox (id, event_type) VALUES (%s, %s)",
                (event_id, operation),
            )
            _dependencies(connection, business_id, revision, blueprint)
            return self.get(business_id)

    def events(self, business_id: UUID) -> tuple[ModelingEvent, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            self.get(business_id)
            rows = connection.execute(
                """SELECT a.* FROM platform_business.audit a
                   JOIN platform_business.outbox o ON o.id = a.id
                   WHERE a.business_id = %s ORDER BY a.occurred_at, a.id""",
                (business_id,),
            ).fetchall()
            return tuple(ModelingEvent.model_validate(row) for row in rows)


def _dependencies(
    connection: psycopg.Connection[Any],
    business_id: UUID,
    revision: int,
    blueprint: Blueprint,
) -> None:
    for dependency in references(blueprint):
        connection.execute(
            """INSERT INTO platform_business.dependency_edges
               (business_id, revision, resource_kind, resource_id, resource_version, path)
               VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
            (
                business_id,
                revision,
                dependency.kind,
                dependency.resource_id,
                dependency.version,
                dependency.path,
            ),
        )
