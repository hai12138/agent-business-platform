import csv
import hmac
import io
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import Response

from agent_platform_api.authorization.api import AccessDependency
from agent_platform_api.authorization.application import Operation

from .models import ExportQuery, ObservationPage, ObservationQuery
from .repository import OperationsRepository

router = APIRouter(prefix="/v1/operations", tags=["operations"])


def repository(request: Request) -> OperationsRepository:
    value = getattr(request.app.state, "operations_repository", None)
    if not isinstance(value, OperationsRepository):
        raise HTTPException(503, "operations repository is not configured")
    return value


Repo = Annotated[OperationsRepository, Depends(repository)]


@router.get("/summary")
def summary(access: AccessDependency, repo: Repo) -> dict[str, int]:
    access.require(Operation("read", "runtime_observation"))
    return repo.summary(access.environment)


@router.get("/{kind}", response_model=ObservationPage)
def observations(
    kind: Literal["audit", "runtime"],
    query: Annotated[ObservationQuery, Query()],
    access: AccessDependency,
    repo: Repo,
) -> ObservationPage:
    access.require(Operation("read", "audit_event" if kind == "audit" else "runtime_observation"))
    return repo.observations(kind, query)


def csv_page(page: ObservationPage) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    fields = [
        "id",
        "source",
        "occurred_at",
        "actor_id",
        "action",
        "resource_type",
        "resource_id",
        "outcome",
        "trace_id",
        "business_id",
        "instance_id",
        "command_id",
        "agent_id",
        "task_id",
        "error_code",
    ]
    writer.writerow(fields)
    for item in page.items:
        row = item.model_dump(mode="json")
        # Preserve CSV as text when opened in a spreadsheet.
        writer.writerow(
            [
                ("'" + str(row[name]))
                if str(row[name] or "").startswith(("=", "+", "-", "@", "\t", "\r"))
                else row[name]
                for name in fields
            ]
        )
    return "\ufeff" + output.getvalue()


@router.post("/{kind}/export")
def export(
    kind: Literal["audit", "runtime"], request: ExportQuery, access: AccessDependency, repo: Repo
) -> Response:
    resource = "audit_event" if kind == "audit" else "runtime_observation"
    access.require(Operation("read", resource))
    access.require(Operation("export", resource))
    if request.query.as_of is None:
        raise HTTPException(422, "export requires the displayed page time")
    page = repo.observations(kind, request.query)
    if not hmac.compare_digest(page.digest, request.expected_digest):
        raise HTTPException(409, "observation page changed; refresh before exporting")
    return Response(
        csv_page(page),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{kind}-page.csv"',
            "Cache-Control": "no-store",
        },
    )
