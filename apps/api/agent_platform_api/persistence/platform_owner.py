"""Owner tenant of platform-wide shared resources: the shared knowledge engine and egress policy."""

from __future__ import annotations

from typing import Any
from uuid import UUID


class OwnerTenantError(Exception):
    pass


def platform_owner_tenant(connection: Any) -> UUID:
    """Tenant of the existing platform-scope egress policy (latest revision), else the oldest
    enabled organization. Independent of whichever tenant the acting administrator selected."""
    row = connection.execute(
        "SELECT tenant_id FROM platform_egress.policies WHERE payload->>'scope'='platform' "
        "ORDER BY revision DESC, id LIMIT 1"
    ).fetchone()
    if row is not None and row[0] is not None:
        return UUID(str(row[0]))
    row = connection.execute(
        "SELECT id FROM platform_organization.organizations WHERE status='enabled' "
        "ORDER BY created_at, id LIMIT 1"
    ).fetchone()
    if row is None:
        raise OwnerTenantError("no enabled organization")
    return UUID(str(row[0]))
