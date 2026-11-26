"""Trusted new-command persistence, not authorization, replay or HTTP composition.

Caller checks current A1 and Role read authority in the owning security transaction.
A7 must resolve actor-bound replay before calling these new-command methods.
"""
from typing import Literal
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.policy_definition import PolicyHead
from agent_platform_api.business.policy_write import (
    PolicyWrite,
    PolicyWriteError,
    PolicyWriteResult,
)

from .business_resources import PostgresModelingResourceCatalog
from .connection import platform_connection


class PostgresBusinessPolicyWrites:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn
        self._roles = PostgresModelingResourceCatalog(dsn)

    def create(self, command: PolicyWrite) -> PolicyWriteResult:
        if command.expected_etag != 0:
            raise PolicyWriteError("policy_request_invalid")
        return self._write(command, None)

    def revise(self, policy_id: UUID, command: PolicyWrite) -> PolicyWriteResult:
        if command.expected_etag <= 0:
            raise PolicyWriteError("policy_request_invalid")
        return self._write(command, policy_id)

    def _write(self, command: PolicyWrite, policy_id: UUID | None) -> PolicyWriteResult:
        operation: Literal["create", "revise"] = "create" if policy_id is None else "revise"
        digest = command.digest(operation, policy_id)
        identity, command_id = policy_id or uuid4(), uuid4()
        try:
            with platform_connection(self._dsn, row_factory=dict_row) as c, c.transaction():
                # Savepoint retains atomicity even if the outer caller catches an error.
                for ref in command.definition.any_of_roles:
                    role = self._roles.get(ResourceKind.ROLE, ref.resource_id)
                    if role is None or not role.usable or role.version != ref.version:
                        raise PolicyWriteError("policy_dependency_unavailable")
                if policy_id is None:
                    head = PolicyHead(id=identity, business_id=command.business_id,
                                      current_version=1, enabled=False, etag=1)
                    c.execute("INSERT INTO platform_business_policy.heads(id,business_id) "
                              "VALUES (%s,%s)", (identity, command.business_id))
                else:
                    row = c.execute("SELECT * FROM platform_business_policy.heads "
                        "WHERE id=%s AND business_id=%s FOR UPDATE",
                        (identity, command.business_id)).fetchone()
                    if row is None:
                        raise PolicyWriteError("policy_not_found")
                    current = PolicyHead.model_validate(row)
                    if current.etag != command.expected_etag:
                        raise PolicyWriteError("policy_etag_conflict")
                    head = PolicyHead(id=identity, business_id=command.business_id,
                        current_version=current.current_version+1, enabled=current.enabled,
                        etag=current.etag+1)
                c.execute("INSERT INTO platform_business_policy.versions "
                    "(policy_id,business_id,version,definition,created_by) VALUES (%s,%s,%s,%s,%s)",
                    (identity, command.business_id, head.current_version,
                     Jsonb(command.definition.model_dump(mode="json", exclude_none=True)),
                     command.actor_id))
                if command.definition.any_of_subjects:
                    present = c.execute(
                        "SELECT to_regclass('platform_business_policy.subject_dependencies') "
                        "IS NOT NULL AS ok"
                    ).fetchone()
                    if present and present["ok"]:
                        for subject in command.definition.any_of_subjects:
                            c.execute(
                                "INSERT INTO platform_business_policy.subject_dependencies "
                                "(policy_id, version, subject) VALUES (%s,%s,%s) "
                                "ON CONFLICT DO NOTHING",
                                (
                                    identity,
                                    head.current_version,
                                    Jsonb(subject.model_dump(mode="json")),
                                ),
                            )
                if policy_id is not None:
                    c.execute("UPDATE platform_business_policy.heads "
                        "SET current_version=%s,etag=%s "
                        "WHERE id=%s AND business_id=%s",
                        (head.current_version, head.etag, identity, command.business_id))
                c.execute("INSERT INTO platform_business_policy.command_receipts "
                    "(command_id,actor_id,business_id,idempotency_key,policy_id,operation,"
                    "request_digest,expected_etag,definition_version,head_etag,enabled,"
                    "success_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                    (command_id, command.actor_id, command.business_id, command.idempotency_key,
                     identity, operation, digest, command.expected_etag, head.current_version,
                     head.etag, head.enabled, 201 if policy_id is None else 200))
                c.execute("INSERT INTO platform_business_policy.audit VALUES (%s,%s,%s)",
                          (command_id, command.authority_version, command.trace_id))
                c.execute("INSERT INTO platform_business_policy.outbox(id) VALUES (%s)",
                          (command_id,))
            return PolicyWriteResult(command_id=command_id, head=head)
        except psycopg.errors.UniqueViolation as error:
            if error.diag.constraint_name == (
                "command_receipts_actor_id_business_id_idempotency_key_key"
            ):
                raise PolicyWriteError("policy_idempotency_conflict") from None
            raise PolicyWriteError("policy_store_unavailable") from None
        except psycopg.Error:
            raise PolicyWriteError("policy_store_unavailable") from None
