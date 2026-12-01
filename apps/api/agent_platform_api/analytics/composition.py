"""Install process analytics on the application when the reader DSN is configured."""

from __future__ import annotations

import os
import re
from uuid import UUID

from fastapi import FastAPI

from agent_platform_api.authorization.application import AccessApplication
from agent_platform_api.authorization.domain import PermissionDomain, ResourceFacts
from agent_platform_api.authorization.tenancy import UNRESOLVED
from agent_platform_api.persistence.tenant_resolver import PostgresTenantResolver

from .config import reader_dsn, writer_dsn
from .execution import ProcessAnalytics
from .results import DatabaseResultStore, ResultStore
from .scope import ProcessScopeResolver


def zone_name() -> str:
    name = os.environ.get("PLATFORM_TIMEZONE", "Asia/Shanghai").strip() or "Asia/Shanghai"
    if not re.fullmatch(r"[A-Za-z0-9_+/-]{1,64}", name):
        raise ValueError("platform_timezone_invalid")
    return name


def install_process_analytics(
    application: FastAPI, access: AccessApplication, database_url: str
) -> ProcessAnalytics | None:
    dsn = reader_dsn()
    if not dsn:
        application.state.process_analytics = None
        return None
    resolver = PostgresTenantResolver(database_url)

    def versions(business_id: UUID) -> tuple[UUID, ...]:
        service = application.state.modeling_service
        return tuple(v.id for v in service.versions(business_id))

    def tenant(business_id: UUID) -> UUID | None:
        found = resolver.tenant_of(
            ResourceFacts(
                "business_definition",
                PermissionDomain.BUSINESS,
                business_id,
                business_id=business_id,
            )
        )
        return None if found is UNRESOLVED or found is None else found  # type: ignore[return-value]

    service = ProcessAnalytics(
        dsn, ProcessScopeResolver(access, versions, tenant), timezone=zone_name()
    )
    application.state.process_analytics = service
    writer = writer_dsn()
    application.state.analytics_results = (
        DatabaseResultStore(writer, dsn) if writer else ResultStore()
    )
    return service
