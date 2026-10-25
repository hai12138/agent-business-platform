"""Append exact observations and retain them if the owning transaction rolls back."""

from agent_platform_api.business.policy_audit import PolicyRuntimeAudit

from .connection import platform_connection, retain_policy_audit_on_rollback

_COLUMNS = tuple(PolicyRuntimeAudit.model_fields)
# Identifiers are fixed internal model names, never supplied by requests.
_INSERT = (
    "INSERT INTO platform_business_policy.runtime_audit ("
    + ",".join(_COLUMNS)
    + ") VALUES ("
    + ",".join(["%s"] * len(_COLUMNS))
    + ")"
)


def append_policy_audit(dsn: str, record: PolicyRuntimeAudit, *, retaining: bool = False) -> None:
    with platform_connection(dsn) as connection:
        connection.execute(_INSERT, tuple(getattr(record, key) for key in _COLUMNS))
        if not retaining:
            retain_policy_audit_on_rollback(dsn, record)
