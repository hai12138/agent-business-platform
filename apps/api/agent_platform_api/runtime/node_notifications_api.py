# ruff: noqa: E501
from __future__ import annotations

import os
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from agent_platform_api.authorization.api import get_access
from agent_platform_api.authorization.domain import Subject, SubjectKind
from agent_platform_api.persistence.connection import platform_connection

router = APIRouter(prefix="/v1", tags=["node-notifications"])


def _subject(request: Request) -> Subject:
    subject = get_access(request).current_subject()
    if subject.kind is not SubjectKind.HUMAN:
        raise HTTPException(403, "human_required")
    return subject


Actor = Annotated[Subject, Depends(_subject)]


def _dsn() -> str:
    dsn = os.getenv("PLATFORM_DATABASE_URL")
    if not dsn:
        raise HTTPException(503, "database is not configured")
    return dsn


@router.get("/node-notifications")
def list_node_notifications(
    actor: Actor, limit: Annotated[int, Query(ge=1, le=50)] = 20
) -> JSONResponse:
    with platform_connection(_dsn()) as connection:
        wechat = connection.execute(
            "SELECT to_regclass('platform_channel_wechat.reminder_deliveries') IS NOT NULL"
        ).fetchone()
        delivery = (
            "(SELECT d.status FROM platform_channel_wechat.reminder_deliveries d "
            "WHERE d.notification_id = n.id ORDER BY d.created_at DESC LIMIT 1)"
            if wechat and wechat[0]
            else "NULL::text"
        )
        rows = connection.execute(
            "SELECT n.id, n.instance_id, n.task_id, n.business_name, n.node_name, n.message, "
            "n.created_at, n.read_at, n.kind, "
            + delivery
            + " FROM platform_runtime.node_notifications n WHERE n.recipient_id = %s "
            "ORDER BY n.created_at DESC, n.id LIMIT %s",
            (actor.id, limit),
        ).fetchall()
        unread = connection.execute(
            "SELECT count(*) FROM platform_runtime.node_notifications WHERE recipient_id = %s AND read_at IS NULL",
            (actor.id,),
        ).fetchone()
    items = [
        {
            "id": str(r[0]),
            "instance_id": str(r[1]),
            "task_id": str(r[2]),
            "business_name": r[3],
            "node_name": r[4],
            "message": r[5],
            "created_at": r[6].isoformat(),
            "read_at": r[7].isoformat() if r[7] else None,
            "kind": r[8],
            "wechat": r[9]
            if r[9] in ("sent", "pending", "failed")
            else ("pending" if r[9] == "retry" else None),
        }
        for r in rows
    ]
    return JSONResponse(
        {"items": items, "unread": int(unread[0]) if unread else 0},
        headers={"Cache-Control": "no-store"},
    )


@router.post("/node-notifications/{notification_id}/read")
def read_node_notification(notification_id: UUID, actor: Actor) -> JSONResponse:
    with platform_connection(_dsn()) as connection:
        row = connection.execute(
            """UPDATE platform_runtime.node_notifications SET read_at = coalesce(read_at, clock_timestamp())
               WHERE id = %s AND recipient_id = %s RETURNING id, read_at""",
            (notification_id, actor.id),
        ).fetchone()
    if row is None:
        raise HTTPException(404, "notification_not_found")
    return JSONResponse({"id": str(row[0]), "read_at": row[1].isoformat()})
