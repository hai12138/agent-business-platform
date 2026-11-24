from urllib.parse import parse_qsl
from uuid import UUID

from fastapi import APIRouter, Request
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from .domain import AccountLabelError
from .http import ROOT, account_error
from .service import AccountLabels

router = APIRouter()


def _ids(query: bytes) -> tuple[UUID, ...]:
    if len(query) > 2048:
        raise ValueError
    pairs = parse_qsl(
        query.decode("ascii"), keep_blank_values=True, strict_parsing=True, max_num_fields=10
    )
    if not 1 <= len(pairs) <= 10 or any(key != "user_id" for key, _ in pairs):
        raise ValueError
    result = tuple(UUID(value) for _, value in pairs)
    if len(set(result)) != len(result) or any(
        str(parsed) != value for parsed, (_, value) in zip(result, pairs, strict=True)
    ):
        raise ValueError
    return result


@router.get(ROOT)
async def account_labels(request: Request) -> JSONResponse:
    try:
        ids = _ids(request.scope.get("query_string", b""))
        if await request.body():
            raise ValueError
    except ValueError:
        return account_error(422, "invalid_account_label_request")
    service = getattr(request.app.state, "account_labels", None)
    if not isinstance(service, AccountLabels):
        return account_error(503, "account_labels_unavailable")
    try:
        labels = await run_in_threadpool(service.read, ids)
    except AccountLabelError as error:
        if error.code in {"human_required", "access_denied"} and error.status_code == 403:
            return account_error(403, error.code)
        return account_error(503, "account_labels_unavailable")
    return JSONResponse(
        {
            "items": [
                {
                    "platform_user_id": str(label.platform_user_id),
                    "username": label.username,
                    "status": label.status,
                }
                for label in labels
            ]
        },
        headers={"Cache-Control": "no-store", "Pragma": "no-cache"},
    )
