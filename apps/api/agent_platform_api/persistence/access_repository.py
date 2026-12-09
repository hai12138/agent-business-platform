from __future__ import annotations

import json
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

from psycopg import errors
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.authorization.catalog import ADMIN_ACTIONS
from agent_platform_api.authorization.domain import (
    AuthorizationDecision,
    DataScope,
    DecisionEffect,
    PermissionDomain,
    PermissionPolicy,
    SubjectKind,
)
from agent_platform_api.authorization.errors import AccessConflictError
from agent_platform_api.authorization.repository import AccessEvent, PolicySnapshot
from agent_platform_api.authorization.service import validate_policy
from agent_platform_api.identity.domain import LifecycleStatus, PlatformUser

from .connection import platform_connection
from .visitor_filter import not_system_visitor

_INSERT_POLICY = """INSERT INTO platform_access.policy_revisions
    (id, domain, platform_role_id, business_role_id, action, resource_type, effect,
     data_scope, resource_ids, environment, business_id, business_version_id, valid_from_version)
    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"""


class PostgresAccessRepository:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self._dsn):
            yield

    def policy_state(self) -> tuple[int, bool]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT policy_version, initialized FROM platform_access.state"
            ).fetchone()
            if row is None:
                raise RuntimeError("access control unavailable")
            return row["policy_version"], row["initialized"]

    def trust_configuration(self) -> tuple[str, str | None]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT environment, trusted_issuer FROM platform_access.state"
            ).fetchone()
            if row is None:
                raise RuntimeError("access control unavailable")
            return row["environment"], row["trusted_issuer"]

    def append_audit(self, decision: AuthorizationDecision) -> None:
        with platform_connection(self._dsn) as connection:
            connection.execute(
                """INSERT INTO platform_access.decision_audit
                   (subject_id, subject_type, action, resource_type, resource_id, decision,
                    decision_code, policy_version, trace_id, timestamp)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    decision.subject_id,
                    decision.subject_type.value,
                    decision.action,
                    decision.resource_type,
                    decision.resource_id,
                    decision.decision.value,
                    decision.decision_code,
                    decision.policy_version,
                    decision.trace_id,
                    decision.timestamp,
                ),
            )

    def append_audits(self, decisions: Sequence[AuthorizationDecision]) -> None:
        if not decisions:
            return
        rows = [
            (
                decision.subject_id,
                decision.subject_type.value,
                decision.action,
                decision.resource_type,
                decision.resource_id,
                decision.decision.value,
                decision.decision_code,
                decision.policy_version,
                decision.trace_id,
                decision.timestamp,
            )
            for decision in decisions
        ]
        placeholders = ", ".join(["(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)"] * len(rows))
        with platform_connection(self._dsn) as connection:
            connection.execute(
                "INSERT INTO platform_access.decision_audit "
                "(subject_id, subject_type, action, resource_type, resource_id, decision, "
                "decision_code, policy_version, trace_id, timestamp) "
                f"VALUES {placeholders}",
                [value for row in rows for value in row],
            )

    def list_audits(self) -> tuple[AuthorizationDecision, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                "SELECT * FROM platform_access.decision_audit ORDER BY timestamp, id"
            ).fetchall()
            return tuple(
                AuthorizationDecision(
                    row["subject_id"],
                    SubjectKind(row["subject_type"]),
                    row["action"],
                    row["resource_type"],
                    row["resource_id"],
                    DecisionEffect(row["decision"]),
                    row["decision_code"],
                    "Access allowed." if row["decision"] == "allow" else "Access denied.",
                    row["policy_version"],
                    row["trace_id"],
                    row["timestamp"],
                )
                for row in rows
            )

    def users(self) -> tuple[PlatformUser, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            hidden = not_system_visitor(connection, "id")
            rows = connection.execute(
                "SELECT * FROM platform_identity.platform_users "
                f"WHERE {hidden} ORDER BY created_at, id"
            ).fetchall()
            return tuple(_user(row) for row in rows)

    def user(self, user_id: UUID) -> PlatformUser | None:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT * FROM platform_identity.platform_users WHERE id = %s", (user_id,)
            ).fetchone()
            return None if row is None else _user(row)

    def assignment_belongs(
        self, domain: PermissionDomain, role_id: UUID, assignment_id: UUID
    ) -> bool:
        with platform_connection(self._dsn) as connection:
            query = (
                "SELECT 1 FROM platform_role.platform_role_assignments "
                "WHERE role_id = %s AND id = %s"
                if domain is PermissionDomain.PLATFORM
                else "SELECT 1 FROM platform_role.business_role_assignments "
                "WHERE role_id = %s AND id = %s"
            )
            return connection.execute(query, (role_id, assignment_id)).fetchone() is not None

    def bootstrap(
        self, platform_user_id: UUID, environment: str = "default", *, trusted_issuer: str
    ) -> UUID:
        """Operator-only local entry point. No HTTP route calls this method."""
        if (
            not environment
            or environment != environment.strip()
            or len(environment) > 64
            or "\x00" in environment
        ):
            raise ValueError("invalid environment")
        if (
            not trusted_issuer
            or trusted_issuer != trusted_issuer.strip()
            or "\x00" in trusted_issuer
        ):
            raise ValueError("explicit trusted issuer required")
        with platform_connection(self._dsn, exclusive=True, row_factory=dict_row) as connection:
            state = connection.execute("SELECT * FROM platform_access.state FOR UPDATE").fetchone()
            if state is None or state["initialized"]:
                raise ValueError("access control already initialized or unavailable")
            if connection.execute(
                "SELECT 1 FROM platform_access.policy_revisions LIMIT 1"
            ).fetchone():
                raise ValueError("existing policy state cannot be overwritten")
            if connection.execute(
                "SELECT 1 FROM platform_role.platform_roles WHERE code = %s",
                ("platform_access_administrator",),
            ).fetchone():
                raise ValueError("reserved role collision")
            user = connection.execute(
                """SELECT u.id FROM platform_identity.platform_users u
                   WHERE u.id = %s AND u.status = 'enabled' AND EXISTS (
                   SELECT 1 FROM platform_identity.identity_bindings b
                   JOIN platform_identity.identity_providers p ON p.id = b.identity_provider_id
                   WHERE b.platform_user_id = u.id AND b.status = 'enabled'
                   AND p.status = 'enabled' AND p.issuer = %s) FOR UPDATE""",
                (platform_user_id, trusted_issuer),
            ).fetchone()
            if user is None:
                raise ValueError("bootstrap requires an enabled bound Human")
            role_id, assignment_id = uuid4(), uuid4()
            connection.execute(
                """INSERT INTO platform_role.platform_roles
                   (id, code, name, description, status, created_at, updated_at)
                   VALUES (%s, %s, %s, %s, 'active', clock_timestamp(), clock_timestamp())""",
                (
                    role_id,
                    "platform_access_administrator",
                    "Access Control Administrator",
                    "Explicit bounded access administration; no Business authority",
                ),
            )
            connection.execute(
                """INSERT INTO platform_role.platform_role_assignments
                   (id, platform_user_id, role_id, status, created_at, updated_at, revoked_at)
                   VALUES (%s, %s, %s, 'active', clock_timestamp(), clock_timestamp(), NULL)""",
                (assignment_id, platform_user_id, role_id),
            )
            for action in ADMIN_ACTIONS:
                connection.execute(
                    _INSERT_POLICY,
                    (
                        uuid4(),
                        "platform",
                        role_id,
                        None,
                        action.action,
                        action.resource_type,
                        "allow",
                        "all",
                        [],
                        environment,
                        None,
                        None,
                        1,
                    ),
                )
            connection.execute(
                """UPDATE platform_access.state SET initialized = true, policy_version = 1,
                   environment = %s, trusted_issuer = %s WHERE singleton""",
                (environment, trusted_issuer),
            )
            trace = str(uuid4())
            connection.execute(
                """INSERT INTO platform_access.decision_audit
                   (subject_id, subject_type, action, resource_type, resource_id, decision,
                    decision_code, policy_version, trace_id, timestamp)
                   VALUES (%s, 'human', 'update', 'permission_policy', %s, 'allow',
                           'operator_bootstrap', 1, %s, %s)""",
                (platform_user_id, role_id, trace, datetime.now(UTC)),
            )
            connection.execute(
                """INSERT INTO platform_access.outbox
                   (id, event_type, policy_version, actor_id, aggregate_id)
                   VALUES (%s, 'bootstrap', 1, %s, %s)""",
                (uuid4(), platform_user_id, role_id),
            )
            return role_id

    def list_events(self) -> tuple[AccessEvent, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                "SELECT * FROM platform_access.outbox ORDER BY occurred_at, id"
            ).fetchall()
            return tuple(AccessEvent(**row) for row in rows)

    def replace_role_policies(
        self,
        domain: PermissionDomain,
        role_id: UUID,
        policies: tuple[PermissionPolicy, ...],
        *,
        expected_version: int,
        actor_id: UUID,
    ) -> PolicySnapshot:
        for policy in policies:
            validate_policy(policy)
            if policy.role_id != role_id or policy.domain is not domain or not policy.enabled:
                raise ValueError("policy role and domain must match its policy set")
        if len({p.id for p in policies}) != len(policies):
            raise ValueError("duplicate policy ID")
        try:
            with platform_connection(self._dsn, exclusive=True, row_factory=dict_row) as connection:
                state = connection.execute(
                    "SELECT * FROM platform_access.state FOR UPDATE"
                ).fetchone()
                if state is None or state["policy_version"] != expected_version:
                    raise AccessConflictError("policy version changed")
                role = connection.execute(
                    "SELECT id FROM platform_role.platform_roles WHERE id = %s"
                    if domain is PermissionDomain.PLATFORM
                    else "SELECT id FROM platform_role.business_roles WHERE id = %s",
                    (role_id,),
                ).fetchone()
                if role is None:
                    raise ValueError("role not found")
                version = expected_version + 1
                connection.execute(
                    """UPDATE platform_access.policy_revisions SET valid_until_version = %s
                       WHERE domain = %s AND COALESCE(platform_role_id, business_role_id) = %s
                       AND valid_until_version IS NULL""",
                    (version, domain.value, role_id),
                )
                for policy in policies:
                    connection.execute(
                        _INSERT_POLICY,
                        (
                            policy.id,
                            policy.domain.value,
                            role_id if domain is PermissionDomain.PLATFORM else None,
                            role_id if domain is PermissionDomain.BUSINESS else None,
                            policy.action,
                            policy.resource_type,
                            policy.effect.value,
                            policy.scope.value,
                            list(policy.resource_ids),
                            policy.environment,
                            policy.business_id,
                            policy.business_version_id,
                            version,
                        ),
                    )
                connection.execute(
                    "UPDATE platform_access.state SET policy_version = %s WHERE singleton",
                    (version,),
                )
                connection.execute(
                    """INSERT INTO platform_access.outbox
                       (id, event_type, policy_version, actor_id, aggregate_id)
                       VALUES (%s, 'policy_replaced', %s, %s, %s)""",
                    (uuid4(), version, actor_id, role_id),
                )
                return self.policy_snapshot()
        except (errors.UniqueViolation, errors.CheckViolation, errors.ForeignKeyViolation) as error:
            raise AccessConflictError("policy conflicts with current state") from error

    def replace_subject_policies(
        self,
        business_id: UUID,
        rows: tuple[dict[str, Any], ...],
        *,
        expected_version: int,
        actor_id: UUID,
    ) -> int:
        """Close the business's open subject rules and insert the new set at one new version."""
        try:
            with platform_connection(self._dsn, exclusive=True, row_factory=dict_row) as connection:
                state = connection.execute(
                    "SELECT * FROM platform_access.state FOR UPDATE"
                ).fetchone()
                if state is None or state["policy_version"] != expected_version:
                    raise AccessConflictError("policy version changed")
                version = expected_version + 1
                connection.execute(
                    "UPDATE platform_access.business_subject_policies SET valid_until_version = %s "
                    "WHERE business_id = %s AND valid_until_version IS NULL",
                    (version, business_id),
                )
                for row in rows:
                    connection.execute(
                        "INSERT INTO platform_access.business_subject_policies "
                        "(id, business_id, business_version_id, subject, action, resource_type, "
                        "effect, data_scope, field_scope, resource_ids, environment, "
                        "valid_from_version) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                        (
                            uuid4(),
                            business_id,
                            row.get("business_version_id"),
                            Jsonb(row["subject"]),
                            row["action"],
                            row["resource_type"],
                            row["effect"],
                            row["data_scope"],
                            row.get("field_scope"),
                            Jsonb([str(v) for v in row.get("resource_ids", ())]),
                            row["environment"],
                            version,
                        ),
                    )
                connection.execute(
                    "UPDATE platform_access.state SET policy_version = %s WHERE singleton",
                    (version,),
                )
                connection.execute(
                    """INSERT INTO platform_access.outbox
                       (id, event_type, policy_version, actor_id, aggregate_id)
                       VALUES (%s, 'subject_policy_replaced', %s, %s, %s)""",
                    (uuid4(), version, actor_id, business_id),
                )
                return version
        except (errors.UniqueViolation, errors.CheckViolation) as error:
            raise AccessConflictError("policy conflicts with current state") from error

    def subject_policies(self, business_id: UUID) -> tuple[dict[str, Any], ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                "SELECT id, business_version_id, subject, action, resource_type, effect, "
                "data_scope, field_scope, resource_ids, environment, valid_from_version "
                "FROM platform_access.business_subject_policies "
                "WHERE business_id = %s AND valid_until_version IS NULL ORDER BY id",
                (business_id,),
            ).fetchall()
        return tuple(rows)

    def policy_history(
        self, domain: PermissionDomain, role_id: UUID
    ) -> tuple[PermissionPolicy, ...]:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            rows = connection.execute(
                """SELECT * FROM platform_access.policy_revisions WHERE domain = %s
                   AND COALESCE(platform_role_id, business_role_id) = %s
                   ORDER BY valid_from_version, id""",
                (domain.value, role_id),
            ).fetchall()
            return tuple(_policy(row) for row in rows)

    def policy_snapshot(self) -> PolicySnapshot:
        with platform_connection(self._dsn, row_factory=dict_row) as connection:
            state = connection.execute("SELECT * FROM platform_access.state FOR SHARE").fetchone()
            if state is None:
                raise RuntimeError("access control unavailable")
            rows = connection.execute(
                "SELECT * FROM platform_access.policy_revisions "
                "WHERE valid_until_version IS NULL ORDER BY id"
            ).fetchall()
            policies = [_policy(r) for r in rows]
            present = connection.execute(
                "SELECT to_regclass('platform_access.business_subject_policies') IS NOT NULL AS ok"
            ).fetchone()
            if present and present["ok"]:
                subject_rows = connection.execute(
                    "SELECT * FROM platform_access.business_subject_policies "
                    "WHERE valid_until_version IS NULL ORDER BY id"
                ).fetchall()
                policies += [_subject_policy(r) for r in subject_rows]
            return PolicySnapshot(state["policy_version"], tuple(policies), state["initialized"])


def _subject_policy(row: dict[str, Any]) -> PermissionPolicy:
    return PermissionPolicy(
        id=row["id"],
        role_id=row["id"],
        domain=PermissionDomain.BUSINESS,
        action=row["action"],
        resource_type=row["resource_type"],
        effect=DecisionEffect(row["effect"]),
        scope=DataScope.ALL
        if row["data_scope"] == "instance_participant"
        else DataScope(row["data_scope"]),
        participant_only=row["data_scope"] == "instance_participant",
        resource_ids=tuple(UUID(str(v)) for v in row["resource_ids"]),
        environment=row["environment"],
        business_id=row["business_id"],
        business_version_id=row["business_version_id"],
        subject=json.dumps(row["subject"], sort_keys=True),
        field_scope=row["field_scope"],
    )


def _policy(row: dict[str, Any]) -> PermissionPolicy:
    return PermissionPolicy(
        id=row["id"],
        role_id=row["platform_role_id"] or row["business_role_id"],
        domain=PermissionDomain(row["domain"]),
        action=row["action"],
        resource_type=row["resource_type"],
        effect=DecisionEffect(row["effect"]),
        scope=DataScope(row["data_scope"]),
        resource_ids=tuple(row["resource_ids"]),
        environment=row["environment"],
        business_id=row["business_id"],
        business_version_id=row["business_version_id"],
    )


def _user(row: dict[str, Any]) -> PlatformUser:
    return PlatformUser(
        row["id"], LifecycleStatus(row["status"]), row["created_at"], row["updated_at"]
    )
