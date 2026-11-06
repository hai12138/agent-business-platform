"""Internal state persistence. Caller authorizes the current request before every call.

The owning security transaction includes A1 and Role read checks. No HTTP/replay service.
"""
from typing import Literal
from uuid import UUID, uuid4

import psycopg
from psycopg.rows import dict_row

from agent_platform_api.business.domain import ResourceKind
from agent_platform_api.business.policy_definition import PolicyHead
from agent_platform_api.business.policy_repository import PolicyReadUnavailable
from agent_platform_api.business.policy_state import PolicyStateWrite
from agent_platform_api.business.policy_write import PolicyWriteError, PolicyWriteResult

from .business_policy_repository import PostgresBusinessPolicyRepository
from .business_resources import PostgresModelingResourceCatalog
from .connection import platform_connection


class PostgresBusinessPolicyState:
    def __init__(self, dsn: str) -> None:
        self._dsn = dsn

    def enable(self, policy_id: UUID, command: PolicyStateWrite) -> PolicyWriteResult:
        return self._set(policy_id, command, True)

    def disable(self, policy_id: UUID, command: PolicyStateWrite) -> PolicyWriteResult:
        return self._set(policy_id, command, False)

    def _set(self, policy_id: UUID, command: PolicyStateWrite, enabled: bool) -> PolicyWriteResult:
        operation: Literal["enable", "disable"] = "enable" if enabled else "disable"
        digest = command.digest(operation, policy_id)
        try:
            with platform_connection(
                self._dsn, row_factory=dict_row, exclusive=True
            ) as c, c.transaction():
                # Require the existing shared latch, including on incomplete installations.
                latch = c.execute(
                    "SELECT singleton FROM platform_access.state FOR UPDATE").fetchone()
                if latch is None:
                    raise PolicyWriteError("policy_store_unavailable")
                receipt = c.execute("SELECT * FROM platform_business_policy.command_receipts "
                    "WHERE actor_id=%s AND business_id=%s AND idempotency_key=%s",
                    (command.actor_id, command.business_id, command.idempotency_key)).fetchone()
                if receipt is not None:
                    if (receipt["operation"], receipt["policy_id"], receipt["request_digest"]) != (
                        operation, policy_id, digest
                    ):
                        raise PolicyWriteError("policy_idempotency_conflict")
                    # Original command projection, not the current head or a public receipt.
                    return PolicyWriteResult(command_id=receipt["command_id"], head=PolicyHead(
                        id=policy_id, business_id=command.business_id,
                        current_version=receipt["definition_version"], enabled=receipt["enabled"],
                        etag=receipt["head_etag"]))
                row = c.execute("SELECT * FROM platform_business_policy.heads "
                    "WHERE id=%s AND business_id=%s FOR UPDATE",
                    (policy_id, command.business_id)).fetchone()
                if row is None:
                    raise PolicyWriteError("policy_not_found")
                current = PolicyHead.model_validate(row)
                if current.etag != command.expected_etag:
                    raise PolicyWriteError("policy_etag_conflict")
                if current.enabled == enabled:
                    raise PolicyWriteError("policy_state_conflict")
                if enabled:
                    version = PostgresBusinessPolicyRepository(self._dsn).version(
                        command.business_id, policy_id, current.current_version)
                    if version is None:
                        raise PolicyWriteError("policy_store_unavailable")
                    catalog = PostgresModelingResourceCatalog(self._dsn)
                    for ref in version.definition.any_of_roles:
                        role = catalog.get(ResourceKind.ROLE, ref.resource_id)
                        if role is None or not role.usable or role.version != ref.version:
                            raise PolicyWriteError("policy_dependency_unavailable")
                head = PolicyHead(id=policy_id, business_id=command.business_id,
                    current_version=current.current_version, enabled=enabled, etag=current.etag+1)
                command_id = uuid4()
                c.execute("UPDATE platform_business_policy.heads SET enabled=%s,etag=%s "
                    "WHERE id=%s AND business_id=%s",
                    (enabled, head.etag, policy_id, command.business_id))
                c.execute("INSERT INTO platform_business_policy.command_receipts "
                    "(command_id,actor_id,business_id,idempotency_key,policy_id,operation,"
                    "request_digest,expected_etag,definition_version,head_etag,enabled,"
                    "success_status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,200)",
                    (command_id, command.actor_id, command.business_id, command.idempotency_key,
                     policy_id, operation, digest, command.expected_etag, head.current_version,
                     head.etag, enabled))
                c.execute("INSERT INTO platform_business_policy.audit VALUES (%s,%s,%s)",
                    (command_id, command.authority_version, command.trace_id))
                c.execute("INSERT INTO platform_business_policy.outbox(id) VALUES (%s)",
                          (command_id,))
            return PolicyWriteResult(command_id=command_id, head=head)
        except (psycopg.Error, PolicyReadUnavailable):
            raise PolicyWriteError("policy_store_unavailable") from None
