"""Composition of the agent-session analytics arguments: one repo factory, no launcher logic."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import FastAPI

from agent_platform_api.agent.errors import AgentError
from agent_platform_api.agent.session_egress import QueryResultEgress
from agent_platform_api.business.application import ModelingApplication
from agent_platform_api.business.domain import ResourceReference
from agent_platform_api.dataqa.agent_tools import DataQaTools
from agent_platform_api.dataqa.live_wiring import live_kwargs
from agent_platform_api.dataqa.service import DataQaApplication

from .tools import AnalyticsTools


def analytics_session_args(app: FastAPI, egress: object | None) -> dict[str, Any]:
    """Extra DshAgentSessionWorker arguments; empty when process analytics is not configured.

    Model-bound query values are decided by the same egress rules as other agent query results
    (`QueryResultEgress.allows`): a field the policy does not allow is masked for the model."""
    service = getattr(app.state, "process_analytics", None)
    results = getattr(app.state, "analytics_results", None)
    data_qa = _data_qa_tools(app, results)
    if service is None or results is None:
        return {"data_qa": data_qa} if data_qa is not None else {}

    def versions(business: UUID) -> list[Any]:
        return list(app.state.modeling_service.versions(business))

    def blocked(business: UUID, field_ids: tuple[str, ...], policy: Any) -> frozenset[str]:
        if not isinstance(egress, QueryResultEgress) or not isinstance(policy, ResourceReference):
            raise AgentError("session_result_egress_unconfigured")
        known: dict[str, Any] = {}
        for version in reversed(versions(business)):
            for item in egress.fields(business, version.id):
                known.setdefault(str(item.id), item)
        return frozenset(
            identity
            for identity in field_ids
            if identity not in known or not egress.allows(known[identity], business, policy)
        )

    def names(businesses: tuple[UUID, ...]) -> dict[UUID, str]:
        modeling = app.state.modeling_service
        return {b: str(modeling.get(b).blueprint.metadata.name) for b in businesses}

    return {
        "analytics": AnalyticsTools(service, results, blocked),
        "business_names": names,
        **({"data_qa": data_qa} if data_qa is not None else {}),
    }


def _data_qa_tools(app: FastAPI, results: object | None) -> DataQaTools | None:
    state = app.state
    access: Any = getattr(state, "access_application", None)
    modeling: Any = getattr(state, "modeling_service", None)
    publications: Any = getattr(state, "dataqa_publications", None)
    facts: Any = getattr(state, "dataqa_facts", None)
    ledger: Any = getattr(state, "dataqa_ledger", None)
    if None in (results, access, modeling, publications, facts, ledger):
        return None

    def application() -> DataQaApplication:
        return DataQaApplication(
            access,
            ModelingApplication(access, modeling),
            publications,
            getattr(state, "dataqa_viewsets", None),
            facts,
            ledger,
            str(getattr(state, "dataqa_reader_dsn", "")),
            runs=getattr(state, "dataqa_runs", None),
            **live_kwargs(state),
        )

    def names(model: UUID) -> str:
        return str(modeling.get(model).blueprint.metadata.name)

    return DataQaTools(application, results, names)  # type: ignore[arg-type]
