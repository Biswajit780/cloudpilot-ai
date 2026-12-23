"""Administrator API routes for HTTP service monitoring."""

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field

from src.api.service_manager import (
    create_monitored_service,
    delete_monitored_service,
    get_monitored_service,
    get_service_check_history,
    get_service_incident_timeline,
    list_monitored_services,
    list_service_incidents,
    perform_service_check,
    update_monitored_service,
)


router = APIRouter(tags=["Service Monitoring"])


class ServiceCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    url: str = Field(min_length=1, max_length=2048)
    interval_seconds: int = Field(default=60, ge=30, le=3600)
    timeout_seconds: float = Field(default=10, ge=1, le=30)
    expected_status_code: int = Field(default=200, ge=100, le=599)


class ServiceUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=100)
    url: str | None = Field(default=None, min_length=1, max_length=2048)
    interval_seconds: int | None = Field(default=None, ge=30, le=3600)
    timeout_seconds: float | None = Field(default=None, ge=1, le=30)
    expected_status_code: int | None = Field(default=None, ge=100, le=599)
    enabled: bool | None = None


def _raise_service_error(exc):
    message = str(exc)

    if "not found" in message.lower():
        raise HTTPException(status_code=404, detail=message)

    raise HTTPException(status_code=400, detail=message)


@router.get("/services")
def services_list(enabled_only: bool = False):
    return {
        "services": list_monitored_services(enabled_only=enabled_only)
    }


@router.post("/services", status_code=201)
def services_create(data: ServiceCreateRequest):
    try:
        return create_monitored_service(**data.model_dump())
    except ValueError as exc:
        _raise_service_error(exc)


@router.get("/services/incidents")
def services_incidents(active_only: bool = False):
    return {
        "incidents": list_service_incidents(active_only=active_only)
    }


@router.get("/services/incidents/{incident_id}/timeline")
def services_incident_timeline(incident_id: str):
    result = get_service_incident_timeline(incident_id)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Service incident not found.",
        )

    return result


@router.get("/services/{service_id}")
def services_get(service_id: str):
    service = get_monitored_service(service_id)

    if service is None:
        raise HTTPException(
            status_code=404,
            detail="Monitored service not found.",
        )

    return service


@router.patch("/services/{service_id}")
def services_update(service_id: str, data: ServiceUpdateRequest):
    updates = data.model_dump(exclude_unset=True)

    if not updates:
        raise HTTPException(
            status_code=400,
            detail="No service updates supplied.",
        )

    try:
        result = update_monitored_service(service_id, **updates)
    except ValueError as exc:
        _raise_service_error(exc)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Monitored service not found.",
        )

    return result


@router.delete("/services/{service_id}")
def services_delete(service_id: str):
    if not delete_monitored_service(service_id):
        raise HTTPException(
            status_code=404,
            detail="Monitored service not found.",
        )

    return {
        "message": "Monitored service deleted.",
        "service_id": service_id,
    }


@router.post("/services/{service_id}/check")
def services_manual_check(service_id: str):
    try:
        result = perform_service_check(service_id)
    except ValueError as exc:
        _raise_service_error(exc)

    return result


@router.get("/services/{service_id}/history")
def services_history(
    service_id: str,
    limit: int = Query(default=50, ge=1, le=500),
):
    if get_monitored_service(service_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Monitored service not found.",
        )

    return {
        "service_id": service_id,
        "history": get_service_check_history(service_id, limit),
    }
