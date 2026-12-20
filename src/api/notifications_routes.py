"""Administrator notification API routes."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from src.api.notification_manager import (
    ALLOWED_SEVERITIES,
    clear_read_notifications,
    delete_notification,
    get_notification_preferences,
    get_unread_count,
    list_notifications,
    mark_all_notifications_read,
    mark_notification_read,
    update_notification_preferences,
)


router = APIRouter(tags=["Notifications"])


class NotificationPreferencesUpdate(BaseModel):
    enabled_severities: list[str]


@router.get("/notifications")
def notifications_list(
    limit: int = Query(default=50, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    unread_only: bool = False,
    read_only: bool = False,
    severity: str | None = None,
    source_type: str | None = None,
):
    if unread_only and read_only:
        raise HTTPException(
            status_code=400,
            detail="Choose either unread_only or read_only.",
        )

    if severity and severity.upper() not in ALLOWED_SEVERITIES:
        raise HTTPException(
            status_code=400,
            detail="Unsupported notification severity.",
        )

    if source_type and source_type.upper() not in {
        "SERVER_INCIDENT", "FORECAST_ALERT", "SERVICE_INCIDENT"
    }:
        raise HTTPException(
            status_code=400,
            detail="Unsupported notification source type.",
        )

    preferences = get_notification_preferences()

    result = list_notifications(
        limit=limit,
        offset=offset,
        unread_only=unread_only,
        read_only=read_only,
        severity=severity,
        source_type=source_type,
        enabled_severities=preferences["enabled_severities"],
    )

    result["unread_count"] = get_unread_count()
    return result


@router.get("/notifications/unread-count")
def notifications_unread_count():
    return {"unread_count": get_unread_count()}


@router.get("/notifications/preferences")
def notifications_preferences():
    return get_notification_preferences()


@router.put("/notifications/preferences")
def notifications_preferences_update(
    payload: NotificationPreferencesUpdate,
):
    try:
        return update_notification_preferences(
            payload.enabled_severities
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/notifications/{notification_id}/read")
def notification_read(notification_id: str):
    if not mark_notification_read(notification_id):
        raise HTTPException(
            status_code=404,
            detail="Notification not found",
        )

    return {"success": True, "notification_id": notification_id}


@router.post("/notifications/read-all")
def notifications_read_all():
    updated = mark_all_notifications_read()

    return {"success": True, "updated": updated}


@router.delete("/notifications/read")
def notifications_clear_read():
    deleted = clear_read_notifications()

    return {"success": True, "deleted": deleted}


@router.delete("/notifications/{notification_id}")
def notification_delete(notification_id: str):
    if not delete_notification(notification_id):
        raise HTTPException(
            status_code=404,
            detail="Notification not found",
        )

    return {"success": True, "notification_id": notification_id}
