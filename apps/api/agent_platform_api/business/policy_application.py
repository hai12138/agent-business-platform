"""Internal authorized commands/readback; callers never receive provisional success."""
from uuid import UUID

import psycopg

from agent_platform_api.authorization.application import AccessApplication, Operation
from agent_platform_api.persistence.business_policy_receipts import PostgresBusinessPolicyReceipts
from agent_platform_api.persistence.business_policy_repository import (
    PostgresBusinessPolicyRepository,
)
from agent_platform_api.persistence.business_policy_state import PostgresBusinessPolicyState
from agent_platform_api.persistence.business_policy_writes import PostgresBusinessPolicyWrites
from agent_platform_api.persistence.connection import (
    platform_connection,
    require_standalone_dispatch,
)

from .policy_commands import (
    CreatePolicy,
    PolicyOperation,
    RevisePolicy,
    SetPolicyState,
    StoredPolicyReceipt,
)
from .policy_repository import PolicyReadUnavailable
from .policy_state import PolicyStateWrite
from .policy_write import PolicyWrite, PolicyWriteError

KIND = "business_policy_management"


class BusinessPolicyApplication:
    def __init__(self, dsn: str, access: AccessApplication) -> None:
        self._dsn, self._access = dsn, access
        self._receipts = PostgresBusinessPolicyReceipts(dsn)
        self._reader = PostgresBusinessPolicyRepository(dsn)
        self._writer = PostgresBusinessPolicyWrites(dsn)
        self._state = PostgresBusinessPolicyState(dsn)

    def command(self, token: str, business_id: UUID, operation: PolicyOperation,
                body: CreatePolicy | RevisePolicy | SetPolicyState,
                policy_id: UUID | None = None) -> StoredPolicyReceipt:
        expected = {"create": CreatePolicy, "revise": RevisePolicy,
                    "enable": SetPolicyState, "disable": SetPolicyState}
        if (type(body) is not expected.get(operation)
            or (policy_id is None) != (operation == "create")):
            raise PolicyWriteError("policy_request_invalid")
        require_standalone_dispatch()
        try:
            with platform_connection(self._dsn), self._access.authenticated(token):
                decision = self._access.require(Operation(
                    "update" if operation == "revise" else operation, KIND, business_id))
                actor_id = self._access.current_subject().id
                attribution = dict(business_id=business_id, actor_id=actor_id,
                    authority_version=decision.policy_version, trace_id=UUID(decision.trace_id))
                values = {**body.model_dump(), **attribution}
                if operation in ("create", "revise"):
                    write = PolicyWrite.model_validate(values)
                    digest = write.digest(operation, policy_id)
                else:
                    assert policy_id is not None
                    state = PolicyStateWrite.model_validate(values)
                    digest = state.digest(operation, policy_id)
                old = self._receipts.find(actor_id, business_id, body.idempotency_key)
                if old is not None:
                    if (old.request_digest != digest or old.receipt.operation != operation
                        or (policy_id is not None and old.receipt.policy_id != policy_id)):
                        raise PolicyWriteError("policy_idempotency_conflict")
                    return old  # The owning context commits before this return becomes observable.
                definition = write.definition if operation in ("create", "revise") else None
                if operation == "enable":
                    assert policy_id is not None
                    head = self._reader.head(business_id, policy_id)
                    version = self._reader.version(business_id, policy_id, head.current_version
                        ) if head is not None else None
                    if version is None:
                        raise PolicyWriteError("policy_not_found")
                    definition = version.definition
                if definition is not None:
                    for role in definition.any_of_roles:
                        self._access.require(Operation("read", "business_role", role.resource_id))
                if operation == "create":
                    self._writer.create(write)
                elif operation == "revise":
                    assert policy_id is not None
                    self._writer.revise(policy_id, write)
                else:
                    assert policy_id is not None
                    getattr(self._state, operation)(policy_id, state)
                result = self._receipts.find(actor_id, business_id, body.idempotency_key)
                if result is None:
                    raise PolicyWriteError("policy_store_unavailable")
                return result
        except (psycopg.Error, PolicyReadUnavailable):
            raise PolicyWriteError("policy_store_unavailable") from None

    def receipt(self, token: str, business_id: UUID, key: UUID) -> StoredPolicyReceipt | None:
        """Read original result only. Absence is NOT proof that an unknown command failed."""
        require_standalone_dispatch()
        try:
            with platform_connection(self._dsn), self._access.authenticated(token):
                self._access.require(Operation("read", KIND, business_id))
                result = self._receipts.find(self._access.current_subject().id, business_id, key)
                if result is not None:
                    operation = result.receipt.operation
                    self._access.require(Operation(
                        "update" if operation == "revise" else operation, KIND, business_id))
                return result
        except (psycopg.Error, PolicyReadUnavailable):
            raise PolicyWriteError("policy_store_unavailable") from None
