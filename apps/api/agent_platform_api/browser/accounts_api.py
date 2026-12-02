"""/v1/me/site-accounts and the pending browser action endpoints (owner only)."""

from __future__ import annotations

import base64
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field

from agent_platform_api.authorization.api import AccessDependency

from .pending import PendingActions, PendingError
from .site_accounts import SiteAccountError, SiteAccountStore

router = APIRouter(prefix="/v1", tags=["agent-browser"])


class AccountBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str = Field(max_length=80)
    site: str = Field(max_length=253)
    username: str = Field(max_length=500)
    password: str = Field(max_length=500)


class AccountPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    label: str | None = Field(default=None, max_length=80)
    site: str | None = Field(default=None, max_length=253)
    username: str | None = Field(default=None, max_length=500)
    password: str | None = Field(default=None, max_length=500)


class AnswerBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=500)


def _accounts(request: Request) -> SiteAccountStore:
    store = getattr(request.app.state, "site_accounts", None)
    if store is None:
        raise HTTPException(503, "site_accounts_unavailable")
    return store  # type: ignore[no-any-return]


def _pending(request: Request) -> PendingActions:
    store = getattr(request.app.state, "browser_pending", None)
    if store is None:
        raise HTTPException(503, "browser_actions_unavailable")
    return store  # type: ignore[no-any-return]


def _fail(error: SiteAccountError | PendingError) -> HTTPException:
    return HTTPException(error.status, {"code": error.code})


@router.get("/me/site-accounts")
def list_accounts(request: Request, access: AccessDependency) -> list[dict[str, Any]]:
    return _accounts(request).list(access.current_subject().id)


@router.post("/me/site-accounts", status_code=201)
def create_account(body: AccountBody, request: Request, access: AccessDependency) -> dict[str, Any]:
    try:
        created = _accounts(request).create(
            access.current_subject().id, body.label, body.site, body.username, body.password
        )
    except SiteAccountError as error:
        raise _fail(error) from error
    return {"id": created["id"], "label": created["label"], "site": created["site"]}


@router.put("/me/site-accounts/{account_id}")
def update_account(
    account_id: UUID, body: AccountPatch, request: Request, access: AccessDependency
) -> dict[str, Any]:
    try:
        return _accounts(request).update(
            access.current_subject().id,
            account_id,
            body.label,
            body.site,
            body.username,
            body.password,
        )
    except SiteAccountError as error:
        raise _fail(error) from error


@router.delete("/me/site-accounts/{account_id}", status_code=204)
def delete_account(account_id: UUID, request: Request, access: AccessDependency) -> None:
    try:
        _accounts(request).delete(access.current_subject().id, account_id)
    except SiteAccountError as error:
        raise _fail(error) from error


def pending_view(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "kind": row["kind"],
        "grant_id": None if row["grant_id"] is None else str(row["grant_id"]),
        "state": row["state"],
        "reason": row["reason"],
        "action": row["action"],
        "target": row["target"],
        "prompt": row["prompt"],
        "page_url": row["page_url"],
        "form_fields": row["form_fields"],
        "has_screenshot": row["screenshot_id"] is not None,
        "has_outcome_screenshot": row["outcome_screenshot_id"] is not None,
        "input_length": row["input_length"],
        "created_at": row["created_at"].isoformat(),
    }


@router.get("/browser-actions/{action_id}")
def read_pending(action_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    row = _pending(request).get(action_id, access.current_subject().id)
    if row is None:
        raise HTTPException(404, {"code": "pending_action_not_found"})
    return pending_view(row)


@router.get("/browser-actions/{action_id}/screenshot")
def pending_screenshot(
    action_id: UUID, request: Request, access: AccessDependency, outcome: bool = False
) -> dict[str, str]:
    png = _pending(request).screenshot(action_id, access.current_subject().id, outcome)
    if png is None:
        raise HTTPException(404, {"code": "screenshot_not_found"})
    return {"png_base64": base64.b64encode(png).decode("ascii")}


def _decide(
    request: Request,
    access: AccessDependency,
    action_id: UUID,
    decision: str,
    text: str | None = None,
) -> dict[str, Any]:
    store, owner = _pending(request), access.current_subject().id
    try:
        if decision == "confirm":
            store.confirm(action_id, owner)
        elif decision == "cancel":
            store.cancel(action_id, owner)
        else:
            store.answer(action_id, owner, text or "")
    except PendingError as error:
        raise _fail(error) from error
    row = store.get(action_id, owner)
    assert row is not None
    return pending_view(row)


@router.post("/browser-actions/{action_id}/confirm")
def confirm_pending(action_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    return _decide(request, access, action_id, "confirm")


@router.post("/browser-actions/{action_id}/cancel")
def cancel_pending(action_id: UUID, request: Request, access: AccessDependency) -> dict[str, Any]:
    return _decide(request, access, action_id, "cancel")


@router.post("/browser-actions/{action_id}/answer")
def answer_pending(
    action_id: UUID, body: AnswerBody, request: Request, access: AccessDependency
) -> dict[str, Any]:
    return _decide(request, access, action_id, "answer", body.text)
