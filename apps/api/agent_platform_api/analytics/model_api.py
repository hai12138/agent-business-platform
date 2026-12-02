"""HTTP surface of the process analytics model. Routes authorize per business themselves."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from agent_platform_api.authorization.api import AccessDependency
from agent_platform_api.authorization.application import Operation

from .model_evaluation import ACCURACY_THRESHOLD, ModelEvaluator
from .model_schema import ModelContent, coverage_issues
from .model_service import AnalyticsModelService, ModelError, Run, Version
from .model_worker import DRAFT_NOTE

router = APIRouter(prefix="/v1/businesses", tags=["process-analytics-model"])


class DraftBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=0)
    content: dict[str, Any]


class FreezeBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    expected_revision: int = Field(ge=1)


class EvaluationBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    restricted_user_id: UUID | None = None


def _service(request: Request) -> AnalyticsModelService:
    service = getattr(request.app.state, "analytics_model_service", None)
    if not isinstance(service, AnalyticsModelService):
        raise HTTPException(503, "analytics_model_unavailable")
    return service


def _evaluator(request: Request) -> ModelEvaluator:
    """Built per request: the port is attached to the app by the launcher after start."""
    state = request.app.state
    port = getattr(state, "analytics_model_port", None)
    service = getattr(state, "analytics_model_service", None)
    analytics = getattr(state, "process_analytics", None)
    if port is None or service is None or analytics is None:
        raise HTTPException(503, "analytics_model_port_unavailable")
    service._registry = port.registry
    return ModelEvaluator(service, analytics, port, analytics._scopes)


def _offered(proposal: dict[str, Any] | None) -> dict[str, Any] | None:
    return None if proposal is None else {k: v for k, v in proposal.items() if k != "invalid"}


def _fail(error: ModelError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code, "issues": error.issues})


def _run_view(run: Run, version: Version | None = None) -> dict[str, Any]:
    return {
        "id": str(run.id),
        "version_id": str(run.version_id),
        "state": run.state,
        "selection_accuracy": run.selection_accuracy,
        "numeric_ok": run.numeric_ok,
        "permission_ok": run.permission_ok,
        "coverage_ok": run.coverage_ok,
        "passed": run.passed,
        "error_code": run.error_code,
        "model_registry_id": str(run.model_registry_id) if run.model_registry_id else None,
        "model_registry_version": run.model_registry_version,
        "content_hash": run.content_hash,
        "created_at": run.created_at.isoformat(),
        "finished_at": run.finished_at.isoformat() if run.finished_at else None,
        "threshold": ACCURACY_THRESHOLD,
    }


def _content(raw: dict[str, Any]) -> ModelContent:
    try:
        return ModelContent.model_validate(raw)
    except ValidationError as error:
        raise HTTPException(
            422,
            {
                "code": "model_content_invalid",
                "issues": [
                    ".".join(str(p) for p in e["loc"]) + ":" + e["type"]
                    for e in error.errors()[:20]
                ],
            },
        ) from error


@router.get("/{business_id}/analytics-model")
def read_model(business_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    access.require(Operation("read", "business_definition", business_id))
    service = _service(request)
    draft = service.repository.draft(business_id)
    return {
        "revision": draft.revision,
        "content": draft.content.model_dump(mode="json"),
        "published_version_id": str(pid)
        if (pid := service.repository.published_id(business_id))
        else None,
        "coverage_issues": coverage_issues(draft.content),
    }


@router.put("/{business_id}/analytics-model")
def save_model(
    business_id: UUID, body: DraftBody, request: Request, access: AccessDependency
) -> dict[str, Any]:
    access.require(Operation("update", "business_definition", business_id))
    content = _content(body.content)
    try:
        draft = _service(request).save_draft(
            business_id, body.expected_revision, content, access.current_subject().id
        )
    except ModelError as error:
        raise _fail(error) from error
    return {"revision": draft.revision, "content": draft.content.model_dump(mode="json")}


@router.post("/{business_id}/analytics-model/proposals", status_code=202)
def propose(business_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    """Queue an AI draft from the data dictionary only; a worker runs it and stores the result."""
    access.require(Operation("update", "business_definition", business_id))
    try:
        identity = _service(request).repository.create_draft_request(
            business_id, access.current_subject().id
        )
    except ModelError as error:
        raise _fail(error) from error
    return {"id": str(identity), "state": "queued"}


@router.get("/{business_id}/analytics-model/proposals/{request_id}")
def read_proposal(
    business_id: UUID, request_id: UUID, request: Request, access: AccessDependency
) -> dict[str, Any]:
    access.require(Operation("read", "business_definition", business_id))
    row = _service(request).repository.draft_request(request_id)
    if row is None or row["business_id"] != business_id:
        raise HTTPException(404, "proposal_not_found")
    return {
        "id": str(row["id"]),
        "state": row["state"],
        "error_code": row["error_code"],
        "items": _offered(row["proposal"]),
        "invalid": (row["proposal"] or {}).get("invalid", []) if row["proposal"] else [],
        "note": DRAFT_NOTE if row["proposal"] is not None else None,
        "raw_output": row["raw_output"],
        "validation_errors": row["validation_errors"],
    }


@router.post("/{business_id}/analytics-model/versions", status_code=201)
def freeze_model(
    business_id: UUID, body: FreezeBody, request: Request, access: AccessDependency
) -> dict[str, Any]:
    access.require(Operation("update", "business_definition", business_id))
    try:
        version = _service(request).freeze(
            business_id, body.expected_revision, access.current_subject().id
        )
    except ModelError as error:
        raise _fail(error) from error
    return {"id": str(version.id), "number": version.number, "content_hash": version.content_hash}


@router.get("/{business_id}/analytics-model/versions")
def list_versions(
    business_id: UUID, request: Request, access: AccessDependency
) -> list[dict[str, Any]]:
    access.require(Operation("read", "business_definition", business_id))
    service = _service(request)
    published = service.repository.published_id(business_id)
    rows = []
    for version in service.repository.versions(business_id):
        runs = service.repository.runs(business_id, version.id)
        rows.append(
            {
                "id": str(version.id),
                "number": version.number,
                "content_hash": version.content_hash,
                "created_at": version.created_at.isoformat(),
                "published": version.id == published,
                "latest_run": _run_view(runs[0]) if runs else None,
                "evidence_valid": service.passing_run(version) is not None,
                "coverage_issues": coverage_issues(version.content),
                "content": version.content.model_dump(mode="json"),
            }
        )
    return rows


@router.post("/{business_id}/analytics-model/versions/{version_id}/evaluations", status_code=202)
def start_evaluation(
    business_id: UUID,
    version_id: UUID,
    body: EvaluationBody,
    request: Request,
    access: AccessDependency,
) -> dict[str, Any]:
    """Queues the run; the worker executes it outside any request."""
    access.require(Operation("update", "business_definition", business_id))
    evaluator = _evaluator(request)
    try:
        run = evaluator.request(
            business_id, version_id, access.current_subject().id, body.restricted_user_id
        )
    except ModelError as error:
        raise _fail(error) from error
    return _run_view(run)


@router.get("/{business_id}/analytics-model/versions/{version_id}/evaluations")
def list_evaluations(
    business_id: UUID, version_id: UUID, request: Request, access: AccessDependency
) -> list[dict[str, Any]]:
    access.require(Operation("read", "business_definition", business_id))
    return [_run_view(r) for r in _service(request).repository.runs(business_id, version_id)]


@router.get("/{business_id}/analytics-model/evaluations/{run_id}")
def read_evaluation(
    business_id: UUID, run_id: UUID, request: Request, access: AccessDependency
) -> dict[str, Any]:
    access.require(Operation("read", "business_definition", business_id))
    repository = _service(request).repository
    run = repository.run(run_id)
    if run is None or run.business_id != business_id:
        raise HTTPException(404, "evaluation_not_found")
    return {**_run_view(run), "cases": repository.cases(run_id)}


@router.post("/{business_id}/analytics-model/versions/{version_id}/publish")
def publish_version(
    business_id: UUID, version_id: UUID, request: Request, access: AccessDependency
) -> dict[str, Any]:
    access.require(Operation("update", "business_definition", business_id))
    try:
        _service(request).publish(business_id, version_id, access.current_subject().id)
    except ModelError as error:
        raise _fail(error) from error
    return {"published_version_id": str(version_id)}
