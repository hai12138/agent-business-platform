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
    from .model_service import AnalyticsModelService, ModelRepository

    models = AnalyticsModelService(ModelRepository(database_url), service)
    models.repository.interrupt_stale_runs()
    service._models = models.published
    application.state.analytics_model_service = models

    def dictionary(business_id: UUID) -> list[dict[str, object]]:
        """The data dictionary only: names, types, options, source nodes and classification."""
        versions = application.state.modeling_service.versions(business_id)
        blueprint = versions[-1].blueprint
        runtime = blueprint.runtime_definition
        owner = {
            str(field_id): task.node_id
            for task in (runtime.human_tasks if runtime else ())
            for field_id in task.editable_field_ids
        }
        return [
            {
                "field_id": str(item.id),
                "name": item.name,
                "type": item.field_type,
                "options": list(item.validation.choices),
                "source_node": owner.get(str(item.id), "发起时填写"),
                "classification": item.classification,
            }
            for item in blueprint.fields
        ]

    application.state.analytics_dictionary = dictionary
    application.state.process_analytics = service
    writer = writer_dsn()
    application.state.analytics_results = (
        DatabaseResultStore(writer, dsn) if writer else ResultStore()
    )
    return service
