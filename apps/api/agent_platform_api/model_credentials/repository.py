"""PostgreSQL metadata journal; no secret material or secret-derived digest enters this port.

Requires the separately reviewed model_credentials_storage SQL draft to be integrated.
Construction never migrates, opens a connection, grants authority or enables a provider.
"""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.events.context import current_event_context
from agent_platform_api.model_governance.domain import (
    MetadataError,
    MetadataRecord,
    ModelConfiguration,
)
from agent_platform_api.persistence.connection import platform_connection
from agent_platform_api.persistence.model_governance_repository import (
    PostgresModelGovernanceRepository,
)

from .domain import (
    PROVISION_REASON,
    REVOKE_REASON,
    CommandReceipt,
    ConnectionTest,
    ConnectionTestRecord,
    CredentialBinding,
    CredentialError,
    TestStatus,
)

_BINDING_SELECT = """
SELECT g.registry_id,r.registry_revision,g.generation,g.owner_id,g.session_id,
       g.provider,g.model_id,g.endpoint,g.created_at,g.expires_at,r.revoked,
       COALESCE(to_jsonb(g)->>'storage','process_memory') AS storage
FROM platform_model_credentials.owner o
JOIN platform_model_credentials.binding_revision r
  ON r.registry_id=o.registry_id AND r.registry_revision=o.current_revision
JOIN platform_model_credentials.generation g
  ON g.registry_id=r.registry_id AND g.generation=r.generation
"""

_COMMAND_REASONS = {
    "provision": PROVISION_REASON,
    "revoke": REVOKE_REASON,
}


def _require_reason(operation: str, reason: str | None) -> None:
    # Free-form command input is deliberately absent from the persistent audit surface.
    if operation not in (*_COMMAND_REASONS, "test") or reason != _COMMAND_REASONS.get(operation):
        raise CredentialError("credential_denied")


def _require_test_transition(previous: ConnectionTest | None, result: ConnectionTest) -> None:
    """Mirror the journal's finite attempt fence; a completed unknown is terminal too."""
    expected_code = {
        "blocked": "connection_test_denied",
        "failed": "connection_test_failed",
        "unknown": "connection_test_unknown" if result.completed_at is not None else None,
    }.get(result.status)
    if result.code != expected_code:
        raise CredentialError("connection_test_conflict")
    if previous is None:
        valid = (
            result.status == "accepted"
            and result.attempt_count == 0
            and result.evidence_kind is None
            and result.completed_at is None
            and result.code is None
        )
    elif previous.completed_at is not None:
        valid = False
    elif previous.status == "accepted":
        valid = (
            result.status == "unknown"
            and result.attempt_count == 1
            and result.completed_at is None
            and result.evidence_kind is None
        ) or (
            result.status == "blocked"
            and result.attempt_count == 0
            and result.completed_at is not None
            and result.evidence_kind is None
        )
    elif previous.status == "unknown":
        valid = result.completed_at is not None and (
            result.status in ("passed", "failed")
            and result.attempt_count == 1
            and result.evidence_kind in ("synthetic_transport", "real_provider")
            or result.status == "unknown"
            and result.attempt_count == 1
            and result.evidence_kind is None
            or result.status == "blocked"
            and result.attempt_count == 1
            and result.evidence_kind is None
        )
    else:
        valid = False
    if not valid or (result.completed_at is not None and result.completed_at < result.created_at):
        raise CredentialError("connection_test_conflict")


class PostgresCredentialRepository:
    """All ordinary reads/writes share the platform transaction and security latch.

    `committed_binding` deliberately reads on a separate read-only connection: an inner
    transaction context may be borrowed from HTTP and is not a proof of durable commit.
    Neither this adapter nor its persisted rows assert that volatile material is available.
    """

    def __init__(self, dsn: str) -> None:
        self.dsn = dsn
        self.models = PostgresModelGovernanceRepository(dsn)

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with platform_connection(self.dsn):
            yield

    def registry(self, registry_id: UUID) -> MetadataRecord:
        return self.models.get("registry", registry_id)

    def credential(self, registry_id: UUID) -> CredentialBinding | None:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                _BINDING_SELECT + " WHERE o.registry_id=%s", (registry_id,)
            ).fetchone()
        return None if row is None else CredentialBinding(**row)

    def committed_binding(self, generation: UUID) -> CredentialBinding | None:
        # Never borrow _active, acquire the security latch or wait for an uncommitted row.
        # Missing/error/timeout is not commit confirmation. The caller still rechecks
        # current authority and binding under the ordinary platform transaction.
        try:
            with psycopg.connect(self.dsn, row_factory=dict_row, connect_timeout=3) as connection:
                connection.read_only = True
                connection.execute("SET LOCAL statement_timeout = '1000ms'")
                connection.execute("SET LOCAL lock_timeout = '100ms'")
                row = connection.execute(
                    _BINDING_SELECT + " WHERE g.generation=%s", (generation,)
                ).fetchone()
            return None if row is None else CredentialBinding(**row)
        except psycopg.Error:
            raise CredentialError("credential_commit_unknown") from None

    def command(self, actor_id: UUID, idempotency_key: UUID) -> CommandReceipt | None:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT actor_id,idempotency_key,operation,registry_id,expected_revision,"
                "generation,registry_revision,reason,test_id "
                "FROM platform_model_credentials.command_receipt "
                "WHERE actor_id=%s AND idempotency_key=%s",
                (actor_id, idempotency_key),
            ).fetchone()
        return None if row is None else CommandReceipt(**row)

    def provision(
        self,
        binding: CredentialBinding,
        expected_revision: int,
        reason: str,
        trace: UUID,
        requested_by: UUID,
    ) -> MetadataRecord:
        return self._save_binding(
            binding, expected_revision, reason, trace, revoke=False, requested_by=requested_by
        )

    def revoke(
        self,
        binding: CredentialBinding,
        expected_revision: int,
        reason: str,
        trace: UUID,
        requested_by: UUID,
    ) -> MetadataRecord:
        return self._save_binding(
            binding, expected_revision, reason, trace, revoke=True, requested_by=requested_by
        )

    def _save_binding(
        self,
        binding: CredentialBinding,
        expected_revision: int,
        reason: str,
        trace: UUID,
        *,
        revoke: bool,
        requested_by: UUID,
    ) -> MetadataRecord:
        _require_reason("revoke" if revoke else "provision", reason)
        with platform_connection(self.dsn) as connection:
            current = self.registry(binding.registry_id)
            config = ModelConfiguration.model_validate(current.configuration)
            previous = self.credential(binding.registry_id)
            if current.revision != expected_revision or (
                binding.registry_revision != expected_revision + 1
            ):
                raise CredentialError("credential_revision_conflict")
            if config.environment != "TEST" or (current.disabled and not revoke):
                raise CredentialError("credential_test_only")
            if previous is not None and previous.owner_id != binding.owner_id:
                raise CredentialError("credential_denied")
            if binding.revoked != revoke:
                raise CredentialError("credential_generation_conflict")
            if revoke:
                if (
                    previous is None
                    or previous.revoked
                    or binding
                    != replace(previous, registry_revision=expected_revision + 1, revoked=True)
                ):
                    raise CredentialError("credential_generation_conflict")
            elif (binding.provider, binding.model_id, binding.endpoint) != (
                config.provider,
                config.model_id,
                config.endpoint,
            ) or (binding.expires_at is not None and binding.expires_at <= binding.created_at):
                raise CredentialError("credential_generation_conflict")
            # Owner/CAS checks above govern recovery after an ordinary metadata edit.
            # Revocation retires the old generation without reattaching its reference;
            # explicit provisioning always binds the newly supplied generation instead.
            revised = (
                config
                if revoke
                else config.model_copy(update={"credential_reference": binding.reference})
            )
            try:
                result = self.models.save(
                    "registry",
                    revised,
                    binding.owner_id,
                    trace,
                    reason,
                    identity=binding.registry_id,
                    expected=expected_revision,
                )
            except MetadataError as error:
                if str(error) == "metadata_revision_conflict":
                    raise CredentialError("credential_revision_conflict") from None
                raise
            if previous is None:
                connection.execute(
                    "INSERT INTO platform_model_credentials.owner "
                    "(registry_id,owner_id,current_revision,created_at) VALUES (%s,%s,%s,%s)",
                    (
                        binding.registry_id,
                        binding.owner_id,
                        binding.registry_revision,
                        binding.created_at,
                    ),
                )
            elif (
                connection.execute(
                    "UPDATE platform_model_credentials.owner SET current_revision=%s "
                    "WHERE registry_id=%s AND owner_id=%s AND current_revision=%s",
                    (
                        binding.registry_revision,
                        binding.registry_id,
                        binding.owner_id,
                        previous.registry_revision,
                    ),
                ).rowcount
                != 1
            ):
                raise CredentialError("credential_revision_conflict")
            if not revoke:
                storage_column = ",storage" if binding.storage == "encrypted_postgres" else ""
                storage_value = (binding.storage,) if storage_column else ()
                connection.execute(
                    "INSERT INTO platform_model_credentials.generation "
                    "(generation,registry_id,owner_id,session_id,provider,model_id,endpoint,"
                    "created_at,expires_at,provision_revision" + storage_column + ") "
                    "VALUES (" + ",".join(["%s"] * (10 + len(storage_value))) + ")",
                    (
                        binding.generation,
                        binding.registry_id,
                        binding.owner_id,
                        binding.session_id,
                        binding.provider,
                        binding.model_id,
                        binding.endpoint,
                        binding.created_at,
                        binding.expires_at,
                        binding.registry_revision,
                    )
                    + storage_value,
                )
            operation = "revoke" if revoke else "provision"
            connection.execute(
                "INSERT INTO platform_model_credentials.binding_revision "
                "(registry_id,registry_revision,generation,revoked,actor_id,trace_id,reason,"
                "changed_at,requested_by) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    binding.registry_id,
                    binding.registry_revision,
                    binding.generation,
                    revoke,
                    binding.owner_id,
                    trace,
                    reason,
                    result.updated_at,
                    requested_by,
                ),
            )
            self._event(
                source_type="credential",
                source_id=binding.registry_id,
                source_revision=binding.registry_revision,
                binding=binding,
                operation=operation,
                trace=trace,
                occurred_at=result.updated_at,
            )
            return result

    def save_command(self, receipt: CommandReceipt) -> None:
        # No request body/digest is accepted. In particular, an ephemeral secret replay
        # fingerprint must never be attached to the durable command receipt.
        _require_reason(receipt.operation, receipt.reason)
        with platform_connection(self.dsn) as connection:
            previous = self.command(receipt.actor_id, receipt.idempotency_key)
            if previous is not None:
                if previous == receipt:
                    return
                raise CredentialError("credential_idempotency_conflict")
            connection.execute(
                "INSERT INTO platform_model_credentials.command_receipt "
                "(actor_id,idempotency_key,operation,registry_id,expected_revision,"
                "generation,registry_revision,reason,test_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    receipt.actor_id,
                    receipt.idempotency_key,
                    receipt.operation,
                    receipt.registry_id,
                    receipt.expected_revision,
                    receipt.generation,
                    receipt.registry_revision,
                    receipt.reason,
                    receipt.test_id,
                ),
            )

    def test(self, test_id: UUID) -> ConnectionTestRecord | None:
        with platform_connection(self.dsn, row_factory=dict_row) as connection:
            row = connection.execute(
                "SELECT t.id,t.registry_id,t.registry_revision,t.generation AS "
                "credential_generation,t.status,t.evidence_kind,t.code,t.attempt_count,"
                "to_jsonb(t)->>'provider_admission_id' AS provider_admission_id,"
                "to_jsonb(t)->>'provider_completion_id' AS provider_completion_id,"
                "t.created_at,t.completed_at,t.requested_by,g.owner_id,g.session_id,g.provider,"
                "g.model_id,"
                "g.endpoint,g.created_at AS binding_created_at,g.expires_at,r.revoked, "
                "COALESCE(to_jsonb(g)->>'storage','process_memory') AS storage "
                "FROM platform_model_credentials.connection_test t "
                "JOIN platform_model_credentials.generation g ON g.generation=t.generation "
                "JOIN platform_model_credentials.binding_revision r "
                "ON r.registry_id=t.registry_id AND r.registry_revision=t.registry_revision "
                "WHERE t.id=%s",
                (test_id,),
            ).fetchone()
        if row is None:
            return None
        binding = CredentialBinding(
            registry_id=row["registry_id"],
            registry_revision=row["registry_revision"],
            generation=row["credential_generation"],
            owner_id=row.pop("owner_id"),
            session_id=row.pop("session_id"),
            provider=row.pop("provider"),
            model_id=row.pop("model_id"),
            endpoint=row.pop("endpoint"),
            created_at=row.pop("binding_created_at"),
            expires_at=row.pop("expires_at"),
            revoked=row.pop("revoked"),
            storage=row.pop("storage"),
        )
        admission = row.pop("provider_admission_id")
        requested_by = row.pop("requested_by")
        if row["status"] in ("blocked", "failed", "unknown"):
            row["failure_code"] = self._failure_code(test_id)
            detail = self._failure_detail(test_id)
            if detail:
                row["failure_detail"] = detail
        if row["status"] == "passed":
            measured = self._measured_dimensions(test_id)
            if measured is not None:
                row["measured_dimensions"] = measured
        return ConnectionTestRecord(
            ConnectionTest.model_validate(row),
            binding.owner_id,
            binding,
            None if admission is None else UUID(admission),
            requested_by=requested_by,
        )

    def _failure_code(self, test_id: UUID) -> str | None:
        with platform_connection(self.dsn) as connection:
            if connection.execute(
                "SELECT to_regclass('platform_provider_execution.completion')"
            ).fetchone() == (None,):
                return None
            found = connection.execute(
                "SELECT payload->>'failure_code' FROM platform_provider_execution.completion "
                "WHERE claim_id=%s AND status<>'passed' ORDER BY completed_at DESC LIMIT 1",
                (test_id,),
            ).fetchone()
        code = None if found is None else found[0]
        valid = isinstance(code, str) and re.fullmatch(r"[a-z][a-z0-9_]{2,79}", code)
        return code if valid else None

    def _failure_detail(self, test_id: UUID) -> str | None:
        with platform_connection(self.dsn) as connection:
            if connection.execute(
                "SELECT to_regclass('platform_provider_execution.completion')"
            ).fetchone() == (None,):
                return None
            found = connection.execute(
                "SELECT payload->>'failure_detail' FROM platform_provider_execution.completion "
                "WHERE claim_id=%s AND status<>'passed' ORDER BY completed_at DESC LIMIT 1",
                (test_id,),
            ).fetchone()
        detail = None if found is None else found[0]
        return detail[:300] if isinstance(detail, str) and detail else None

    def _measured_dimensions(self, test_id: UUID) -> int | None:
        with platform_connection(self.dsn) as connection:
            if connection.execute(
                "SELECT to_regclass('platform_provider_execution.completion')"
            ).fetchone() == (None,):
                return None
            found = connection.execute(
                "SELECT payload->>'measured_dimensions' "
                "FROM platform_provider_execution.completion "
                "WHERE claim_id=%s AND status='passed' ORDER BY completed_at DESC LIMIT 1",
                (test_id,),
            ).fetchone()
        value = None if found is None else found[0]
        return int(value) if isinstance(value, str) and re.fullmatch(r"[0-9]{1,5}", value) else None

    def pending_provider(self, admissions: tuple[UUID, ...], limit: int = 1) -> tuple[UUID, ...]:
        if type(limit) is not int or not 1 <= limit <= 100 or len(admissions) > 100:
            raise CredentialError("connection_test_capacity_exceeded")
        if not admissions:
            return ()
        with platform_connection(self.dsn) as connection:
            rows = connection.execute(
                "SELECT id FROM platform_model_credentials.connection_test "
                "WHERE status='accepted' AND provider_admission_id=ANY(%s) "
                "ORDER BY created_at,id LIMIT %s",
                (list(admissions), limit),
            ).fetchall()
        return tuple(row[0] for row in rows)

    def save_test(
        self,
        record: ConnectionTestRecord,
        expected_status: TestStatus | None,
    ) -> bool:
        result = ConnectionTest.model_validate(record.result.model_dump())
        binding = record.binding
        if (
            result.registry_id != binding.registry_id
            or result.registry_revision != binding.registry_revision
            or result.credential_generation != binding.generation
            or record.owner_id != binding.owner_id
            or binding.revoked
            or (record.provider_admission_id is None and result.provider_completion_id is not None)
        ):
            raise CredentialError("connection_test_conflict")
        event = current_event_context()
        if (
            event is None
            or event.actor_kind != "human"
            or event.actor_id != (record.requested_by or record.owner_id)
        ):
            raise CredentialError("credential_denied")
        trace = event.trace_id
        now = datetime.now(UTC)
        provider = record.provider_admission_id is not None
        with platform_connection(self.dsn) as connection:
            if expected_status is None:
                _require_test_transition(None, result)
                changed = connection.execute(
                    "INSERT INTO platform_model_credentials.connection_test "
                    "(id,registry_id,registry_revision,generation,owner_id,status,evidence_kind,"
                    "code,attempt_count,created_at,completed_at,revision,requested_by"
                    + (",provider_admission_id,provider_completion_id" if provider else "")
                    + ") VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,1,%s"
                    + (",%s,%s" if provider else "")
                    + ") "
                    "ON CONFLICT (id) DO NOTHING RETURNING revision",
                    (
                        result.id,
                        result.registry_id,
                        result.registry_revision,
                        result.credential_generation,
                        record.owner_id,
                        result.status,
                        result.evidence_kind,
                        result.code,
                        result.attempt_count,
                        result.created_at,
                        result.completed_at,
                        record.requested_by,
                    )
                    + (
                        (record.provider_admission_id, result.provider_completion_id)
                        if provider
                        else ()
                    ),
                ).fetchone()
            else:
                previous = self.test(result.id)
                if previous is None or previous.result.status != expected_status:
                    return False
                if (
                    previous.binding,
                    previous.owner_id,
                    previous.requested_by,
                    previous.result.created_at,
                    previous.provider_admission_id,
                ) != (
                    binding,
                    record.owner_id,
                    record.requested_by,
                    result.created_at,
                    record.provider_admission_id,
                ):
                    raise CredentialError("connection_test_conflict")
                _require_test_transition(previous.result, result)
                changed = connection.execute(
                    "UPDATE platform_model_credentials.connection_test "
                    "SET status=%s,evidence_kind=%s,code=%s,attempt_count=%s,completed_at=%s,"
                    "revision=revision+1"
                    + (",provider_completion_id=%s" if provider else "")
                    + " WHERE id=%s AND status=%s RETURNING revision",
                    (
                        result.status,
                        result.evidence_kind,
                        result.code,
                        result.attempt_count,
                        result.completed_at,
                    )
                    + ((result.provider_completion_id,) if provider else ())
                    + (result.id, expected_status),
                ).fetchone()
            if changed is None:
                return False
            revision = int(changed[0])
            connection.execute(
                "INSERT INTO platform_model_credentials.test_revision "
                "(test_id,revision,status,evidence_kind,code,attempt_count,completed_at,"
                "trace_id,changed_at"
                + (",provider_completion_id" if provider else "")
                + ") VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s"
                + (",%s" if provider else "")
                + ")",
                (
                    result.id,
                    revision,
                    result.status,
                    result.evidence_kind,
                    result.code,
                    result.attempt_count,
                    result.completed_at,
                    trace,
                    now,
                )
                + ((result.provider_completion_id,) if provider else ()),
            )
            self._event(
                source_type="test",
                source_id=result.id,
                source_revision=revision,
                binding=binding,
                operation="test." + result.status,
                trace=trace,
                occurred_at=now,
            )
            return True

    def _event(
        self,
        *,
        source_type: str,
        source_id: UUID,
        source_revision: int,
        binding: CredentialBinding,
        operation: str,
        trace: UUID,
        occurred_at: datetime,
    ) -> None:
        event_id = uuid4()
        payload = {
            "schema": "model-credentials.v1",
            "id": str(event_id),
            "source_type": source_type,
            "source_id": str(source_id),
            "source_revision": source_revision,
            "registry_id": str(binding.registry_id),
            "registry_revision": binding.registry_revision,
            "generation": str(binding.generation),
            "operation": operation,
            "actor_id": str(binding.owner_id),
            "trace_id": str(trace),
        }
        with platform_connection(self.dsn) as connection:
            connection.execute(
                "INSERT INTO platform_model_credentials.outbox "
                "(id,source_type,source_id,source_revision,registry_id,registry_revision,generation,"
                "operation,actor_id,trace_id,occurred_at,payload) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                (
                    event_id,
                    source_type,
                    source_id,
                    source_revision,
                    binding.registry_id,
                    binding.registry_revision,
                    binding.generation,
                    operation,
                    binding.owner_id,
                    trace,
                    occurred_at,
                    Jsonb(payload),
                ),
            )
