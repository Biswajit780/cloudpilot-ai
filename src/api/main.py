from src.agent.incident_predictor import predict_server_incident
from src.logging.config import configure_logging
from src.api.forecast_manager import (
    process_server_forecast,
    get_forecast_summary,
    get_forecast_history,
    get_forecast_alerts,
    acknowledge_forecast_alert,
)
import os
import asyncio
from contextlib import asynccontextmanager
import secrets

from fastapi import Header
from src.api.server_manager import (
    receive_heartbeat,
    get_servers,
    get_server_metrics,
    get_server_network_traffic,
    update_server_metadata,
    save_server_infrastructure,
    get_server_infrastructure,
    save_network_diagnostics,
    get_server_network_diagnostics
)

from pydantic import BaseModel, Field, StringConstraints
from typing import Annotated

from src.api.notification_manager import backfill_active_notifications
from src.api.service_scheduler import service_scheduler
from src.api.backup_scheduler import backup_scheduler, get_backup_health
from src.api.container_monitor import (
    update_container_metrics,
    get_container_metrics,
)
from src.api.container_observability_manager import (
    ingest_container_snapshot,
    get_container_detail,
    get_container_history,
    get_container_incidents,
    get_container_forecasts,
    get_container_correlations,
    get_latest_container_snapshots,
    acknowledge_container_incident,
    reopen_container_incident,
)
from src.api.infrastructure_manager import (
    sync_discovered_components,
    get_infrastructure_summary,
    get_infrastructure_components,
    get_infrastructure_changes,
    get_infrastructure_topology,
    get_infrastructure_change_limit,
    get_infrastructure_drift,
    get_infrastructure_health,
    get_infrastructure_change_impact,
)

from src.api.database import (
    initialize_database,
    get_all_acknowledgments,
    save_acknowledgment,
    remove_acknowledgment,
    get_connection
)

from pathlib import Path
import time

from src.api.observability_manager import (
    record_request,
    get_request_summary,
    record_audit_event,
    get_audit_events,
)

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from src.api.auth import (
    validate_login_origin,
    authenticate_admin,
    create_access_token,
    get_current_admin,
    require_csrf,
    set_auth_cookies,
    clear_auth_cookies,
    login_rate_limiter,
    authenticate_identity,
    create_identity_access_token,
    get_current_identity,
    require_identity_csrf,
    permission_for_request,
    password_hash,
)

from fastapi.responses import FileResponse

from src.agent.collector import (
    collect_metrics,
    check_alerts
)

from src.agent.log_analyzer import (
    analyze_log_entries,
    generate_ai_analysis
)

from src.agent.root_cause_analyzer import analyze_incident

from src.api.incident_correlation import correlate_incidents

from src.agent.incident_detector import generate_incidents

from src.api.server_incident_manager import (
    evaluate_metric_incidents,
    evaluate_network_spikes,
    evaluate_network_health,
    get_server_incidents,
    acknowledge_server_incident,
    reopen_server_incident,
    sync_server_availability_incidents,
)

class SessionDurationUpdate(BaseModel):
    duration_hours: int = Field(ge=1, le=24)


class AdminLoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=256)


class MFAVerifyRequest(BaseModel):
    challenge_token: str = Field(min_length=20, max_length=4096)
    code: str = Field(min_length=4, max_length=32)


class MFACodeRequest(BaseModel):
    code: str = Field(min_length=6, max_length=32)


class MFAEnforcementRequest(BaseModel):
    enabled: bool


class GuestLoginRequest(BaseModel):
    access_key: str = Field(min_length=20, max_length=200)


class GuestCreateRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    starts_at: str
    expires_at: str
    permissions: list[str] = Field(default_factory=list)


class GuestUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    starts_at: str | None = None
    expires_at: str | None = None
    permissions: list[str] | None = None


class UserCreateRequest(BaseModel):
    display_name: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=12, max_length=256)
    role: str = Field(default="USER", pattern="^(OWNER|USER)$")
    permissions: list[str] = Field(default_factory=list)
    owner_id: str | None = None


class UserUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=100)
    permissions: list[str] | None = None


class UserStatusRequest(BaseModel):
    active: bool


class UserPasswordResetRequest(BaseModel):
    new_password: str = Field(min_length=12, max_length=256)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=12, max_length=256)


class GroupCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(default="", max_length=500)
    permissions: list[str] = Field(default_factory=list)


class GroupUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = Field(default=None, max_length=500)
    permissions: list[str] | None = None


class GroupStatusRequest(BaseModel):
    active: bool


class GroupMemberRequest(BaseModel):
    user_id: str = Field(min_length=1, max_length=100)


class AcknowledgmentRequest(BaseModel):
    acknowledged_by: str = Field(min_length=1, max_length=100)

class ServerMetadataUpdate(BaseModel):
    environment: str = Field(
        pattern="^(Development|Staging|Production|Unassigned)$"
    )
    server_group: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=1,
            max_length=80,
        ),
    ]


class ServerHeartbeat(BaseModel):
    server_id: str
    hostname: str
    ip_address: str
    platform: str
    agent_version: str
    timestamp: str

    cpu_usage: float = Field(ge=0, le=100, allow_inf_nan=False)
    memory_usage: float = Field(ge=0, le=100, allow_inf_nan=False)
    available_memory_mb: float = Field(ge=0, allow_inf_nan=False)
    disk_usage: float = Field(ge=0, le=100, allow_inf_nan=False)

    network_sent_bytes: int = Field(ge=0)
    network_recv_bytes: int = Field(ge=0)

    # Optional for compatibility with older monitoring agents
    infrastructure: dict | None = None
    network_diagnostics: dict | None = None
    container_metrics: dict | None = None

# Project configuration
BASE_DIR = Path(__file__).resolve().parents[2]

LOG_FILE = BASE_DIR / "logs" / "api.log"


# Expired Recycle Bin entries are permanently removed once per day.
async def recycle_bin_cleanup_loop():
    from src.api.rbac_manager import purge_expired_recycle_bin

    while True:
        try:
            result = await asyncio.to_thread(purge_expired_recycle_bin)
            api_logger.info("Recycle Bin expiry cleanup completed: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception:
            api_logger.exception("Recycle Bin expiry cleanup failed")

        await asyncio.sleep(24 * 60 * 60)


# Manage background services through the FastAPI lifespan.
@asynccontextmanager
async def lifespan(app: FastAPI):
    from src.api.auth import validate_security_configuration

    validate_security_configuration()
    await service_scheduler.start()
    cleanup_task = None
    try:
        await backup_scheduler.start()
        cleanup_task = asyncio.create_task(recycle_bin_cleanup_loop())
        try:
            yield
        finally:
            if cleanup_task is not None:
                cleanup_task.cancel()
                try:
                    await cleanup_task
                except asyncio.CancelledError:
                    pass
            await backup_scheduler.stop()
    finally:
        await service_scheduler.stop()


# Initialize FastAPI
app = FastAPI(
    title="CloudPilot AI",
    description="AI-powered Cloud Monitoring and Incident Response Assistant",
    version="1.0.0",
    lifespan=lifespan,
)


# Centralized handling for unexpected API errors.
api_logger = configure_logging("api")


@app.exception_handler(Exception)
async def unexpected_exception_handler(request: Request, exc: Exception):
    api_logger.exception(
        "Unhandled API exception: %s %s",
        request.method,
        request.url.path,
    )

    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )

initialize_database()
from src.api.rbac_manager import initialize_rbac_tables
initialize_rbac_tables()

from src.api.guest_access import initialize_guest_access_tables
initialize_guest_access_tables()

from src.api.mfa import initialize_mfa_tables
initialize_mfa_tables()

with get_connection() as connection:
    backfilled_count = backfill_active_notifications(connection)

api_logger.info(
    "Historical notification backfill completed: %s notifications created",
    backfilled_count,
)


PUBLIC_PATHS = {
    "/",
    "/health",
    "/auth/login",
    "/auth/guest-login",
    "/auth/mfa/verify",
}

AGENT_PATHS = {
    "/servers/heartbeat",
}

CSRF_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    """Apply baseline security headers to every API response."""
    response = await call_next(request)

    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=()"
    )

    return response


@app.middleware("http")
async def administrator_auth_middleware(request: Request, call_next):
    path = request.url.path
    method = request.method.upper()

    if method == "OPTIONS":
        return await call_next(request)

    if path in PUBLIC_PATHS or path in AGENT_PATHS:
        return await call_next(request)

    try:
        identity = get_current_identity(request)
        request.state.current_user = identity

        if method in CSRF_METHODS:
            require_identity_csrf(request, identity)

        if identity.get("force_password_change") and path not in {
            "/auth/me",
            "/auth/logout",
            "/auth/change-password",
        }:
            raise HTTPException(
                status_code=403,
                detail="Change your temporary password before continuing.",
            )

        permission_for_request(path, method, identity)

    except HTTPException as exc:
        return JSONResponse(
            status_code=exc.status_code,
            content={"detail": exc.detail},
        )

    return await call_next(request)


@app.middleware("http")
async def api_observability_middleware(request: Request, call_next):
    started = time.perf_counter()

    try:
        response = await call_next(request)
        status_code = response.status_code
        return response
    except Exception:
        status_code = 500
        raise
    finally:
        duration_ms = (time.perf_counter() - started) * 1000
        record_request(
            request.method,
            request.url.path,
            status_code,
            duration_ms,
        )


@app.get("/dashboard", include_in_schema=False)
def dashboard():
    dashboard_file = Path(__file__).with_name("dashboard.html")
    return FileResponse(dashboard_file)

# Home endpoint
@app.get("/")
def home():

    return {
        "application": "CloudPilot AI",
        "version": "1.0.0",
        "status": "running",
        "message": "Welcome to CloudPilot AI Backend"
    }


# Health check endpoint
@app.get("/health")
def health_check():

    return {
        "status": "healthy",
        "service": "CloudPilot AI API"
    }


# System monitoring endpoint
@app.get("/metrics")
def system_metrics():

    metrics = collect_metrics()

    alerts = check_alerts(metrics)

    return {
        "system_metrics": metrics,
        "alerts": alerts,
        "status": "WARNING" if alerts else "HEALTHY"
    }


# Log summary endpoint
@app.get("/logs/summary")
def logs_summary():
    if not LOG_FILE.exists():
        raise HTTPException(status_code=404, detail="Log file not found")

    logs = LOG_FILE.read_text(encoding="utf-8").splitlines()
    counts = analyze_log_entries(logs)

    return {
        "total_logs": len(logs),
        "errors": counts["ERROR"],
        "warnings": counts["WARNING"],
        "info": counts["INFO"],
        "debug": counts["DEBUG"]
    }

@app.get("/logs/recent")
def recent_logs(limit: int = 50):
    if not LOG_FILE.exists():
        raise HTTPException(status_code=404, detail="Log file not found")

    limit = max(1, min(limit, 200))

    logs = LOG_FILE.read_text(encoding="utf-8").splitlines()

    latest_logs = logs[-limit:][::-1]

    return {
        "count": len(latest_logs),
        "logs": latest_logs
    }


# AI log analysis endpoint
@app.post("/logs/analyze")
def ai_log_analysis():

    if not LOG_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="Log file not found"
        )

    with open(LOG_FILE, "r", encoding="utf-8") as file:
        logs = file.readlines()

    if not logs:
        raise HTTPException(
            status_code=400,
            detail="Log file is empty"
        )

    statistics = analyze_log_entries(logs)

    analysis = generate_ai_analysis(logs)

    if analysis.startswith("Ollama connection error"):
        raise HTTPException(
            status_code=503,
            detail=analysis
        )

    return {
        "application": "CloudPilot AI",
        "ai_model": "llama3.2:1b",
        "log_statistics": {
            "total_logs": len(logs),
            "errors": statistics["ERROR"],
            "warnings": statistics["WARNING"],
            "info": statistics["INFO"]
        },
        "ai_analysis": analysis
    }
# Incident detection endpoint
@app.get("/incidents")
def get_incidents():

    if not LOG_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="Log file not found"
        )

    logs = LOG_FILE.read_text(encoding="utf-8").splitlines()

    incidents = generate_incidents(logs)

    acknowledgments = get_all_acknowledgments()

    for incident in incidents:
        acknowledgment = acknowledgments.get(
            incident["incident_id"]
        )

        incident["acknowledged"] = (
            acknowledgment["acknowledged"]
            if acknowledgment else False
        )

        incident["acknowledged_by"] = (
            acknowledgment["acknowledged_by"]
            if acknowledgment else None
        )

        incident["acknowledged_at"] = (
            acknowledgment["acknowledged_at"]
            if acknowledgment else None
        )

    severity_summary = {
        "CRITICAL": 0,
        "HIGH": 0,
        "MEDIUM": 0,
        "LOW": 0,
        "INFORMATIONAL": 0
    }

    status_summary = {
        "INVESTIGATION REQUIRED": 0,
        "RECOVERY OBSERVED": 0
    }

    for incident in incidents:
        severity = incident["severity"]
        status = incident["status"]

        if severity in severity_summary:
            severity_summary[severity] += 1

        if status in status_summary:
            status_summary[status] += 1

    return {
        "application": "CloudPilot AI",
        "total_incidents": len(incidents),
        "severity_summary": severity_summary,
        "status_summary": status_summary,
        "incidents": incidents
    }

# Acknowledge an incident
@app.put("/incidents/{incident_id}/acknowledge")
def acknowledge_incident(
    incident_id: str,
    request: AcknowledgmentRequest
):
    if not LOG_FILE.exists():
        raise HTTPException(
            status_code=404,
            detail="Log file not found"
        )

    logs = LOG_FILE.read_text(
        encoding="utf-8"
    ).splitlines()

    incidents = generate_incidents(logs)

    valid_ids = {
        incident["incident_id"]
        for incident in incidents
    }

    if incident_id not in valid_ids:
        raise HTTPException(
            status_code=404,
            detail="Incident not found"
        )

    acknowledged_by = request.acknowledged_by.strip()

    if not acknowledged_by:
        raise HTTPException(
            status_code=422,
            detail="Engineer name cannot be empty"
        )

    return save_acknowledgment(
        incident_id,
        acknowledged_by
    )


# Remove incident acknowledgment
@app.delete("/incidents/{incident_id}/acknowledgment")
def reopen_incident(incident_id: str):

    if not remove_acknowledgment(incident_id):
        raise HTTPException(
            status_code=404,
            detail="Acknowledgment not found"
        )

    return {
        "message": "Incident acknowledgment removed",
        "incident_id": incident_id,
        "acknowledged": False
    }

def verify_agent_token(token):
    expected_token = os.getenv("CP_AGENT_TOKEN")

    if not expected_token:
        raise HTTPException(
            status_code=503,
            detail="Agent authentication is not configured"
        )

    if not token or not secrets.compare_digest(token, expected_token):
        raise HTTPException(
            status_code=401,
            detail="Invalid agent token"
        )


@app.post("/servers/heartbeat")
def server_heartbeat(
    data: ServerHeartbeat,
    x_agent_token: str | None = Header(default=None, alias="X-Agent-Token")
):
    verify_agent_token(x_agent_token)

    heartbeat_data = data.model_dump()

    # Keep infrastructure and network diagnostics separate
    infrastructure = heartbeat_data.pop("infrastructure", None)
    network_diagnostics = heartbeat_data.pop("network_diagnostics", None)
    container_metrics = heartbeat_data.pop("container_metrics", None)
    container_snapshot = container_metrics

    if container_metrics is not None:
        update_container_metrics(container_metrics)

    network_interfaces = (
        infrastructure.get("network_interfaces", [])
        if infrastructure else []
    )

    heartbeat_result = receive_heartbeat(
        heartbeat_data,
        network_interfaces=network_interfaces,
    )

    container_ingestion = {"saved": False, "reason": "no_snapshot"}
    if isinstance(container_snapshot, dict):
        container_ingestion = ingest_container_snapshot(
            heartbeat_data["server_id"], container_snapshot
        )

    network_health_incidents = []

    if network_diagnostics:
        diagnostic_save_result = save_network_diagnostics(
            heartbeat_data["server_id"],
            network_diagnostics,
        )

        if diagnostic_save_result and diagnostic_save_result.get("saved"):
            network_health_incidents = evaluate_network_health(
                heartbeat_data["server_id"],
                network_diagnostics.get("checked_at"),
            )

    if infrastructure:
        save_server_infrastructure(
            heartbeat_data["server_id"],
            infrastructure
        )

    if infrastructure or (
        isinstance(container_snapshot, dict)
        and container_snapshot.get("available") is True
    ):
        sync_discovered_components(
            heartbeat_data["server_id"],
            inventory=infrastructure,
            containers=container_snapshot,
        )

    detected_incidents = evaluate_metric_incidents(heartbeat_data)

    network_incidents = evaluate_network_spikes(
        heartbeat_data["server_id"],
        heartbeat_data["timestamp"],
    )

    metric_history = get_server_metrics(
        heartbeat_data["server_id"],
        limit=50,
    )

    forecast = process_server_forecast(
        heartbeat_data["server_id"],
        metric_history["metrics"] if metric_history else [],
    )

    return {
        **heartbeat_result,
        "detected_incidents": detected_incidents,
        "network_incidents": network_incidents,
        "network_health_incidents": network_health_incidents,
        "forecast": forecast,
        "container_ingestion": container_ingestion,
    }

@app.get("/servers/reliability-intelligence")
def server_reliability_intelligence_route(sla_target: float = 99.9):
    from src.api.server_reliability_manager import (
        get_server_reliability_intelligence,
    )
    if not 90 <= sla_target <= 100:
        raise HTTPException(
            status_code=400,
            detail="SLA target must be between 90 and 100.",
        )
    sync_server_availability_incidents()
    return get_server_reliability_intelligence(sla_target)


@app.get("/servers/availability-intelligence")
def server_availability_intelligence_route():
    from src.api.server_availability_intelligence import (
        get_server_availability_intelligence,
    )
    sync_server_availability_incidents()
    return get_server_availability_intelligence()




@app.get("/fleet/capacity-intelligence")
def fleet_capacity_intelligence_route():
    from src.api.fleet_capacity_manager import (
        get_fleet_capacity_intelligence,
    )
    return get_fleet_capacity_intelligence()


@app.get("/servers")
def list_servers():
    servers = get_servers()

    return {
        "count": len(servers),
        "servers": servers
    }

@app.put("/servers/{server_id}/metadata")
def update_server_metadata_route(
    server_id: str,
    data: ServerMetadataUpdate
):
    result = update_server_metadata(
        server_id,
        data.environment,
        data.server_group
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Server not found"
        )

    return {
        "message": "Server metadata updated successfully",
        "server": result
    }


@app.get("/servers/{server_id}/metrics")
def server_metrics(server_id: str, limit: int = 50):
    result = get_server_metrics(server_id, limit)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Server not found"
        )

    return result


@app.get("/servers/{server_id}/network-diagnostics")
def server_network_diagnostics(server_id: str, limit: int = 100):
    result = get_server_network_diagnostics(server_id, limit)

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Server not found"
        )

    return result


@app.get("/servers/{server_id}/network-traffic")
def server_network_traffic(
    server_id: str,
    limit: int = 100,
    interface_name: str | None = None,
):
    result = get_server_network_traffic(
        server_id,
        limit=limit,
        interface_name=interface_name,
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Server not found"
        )

    return result


@app.get("/servers/{server_id}/infrastructure")
def server_infrastructure(server_id: str):
    """Return the latest discovered infrastructure for a server."""

    servers = get_servers()
    server = next(
        (item for item in servers if item["server_id"] == server_id),
        None
    )

    if server is None:
        raise HTTPException(
            status_code=404,
            detail="Server not found"
        )

    inventory = get_server_infrastructure(server_id)

    return {
        "server_id": server_id,
        "status": "AVAILABLE" if inventory else "PENDING",
        "infrastructure": inventory
    }


@app.get("/servers/{server_id}/prediction")
def server_incident_prediction(server_id: str):
    """Predict potential resource incidents for one server."""

    metrics_result = get_server_metrics(server_id, limit=50)

    if metrics_result is None:
        raise HTTPException(
            status_code=404,
            detail="Server not found"
        )

    prediction = predict_server_incident(
        metrics_result["metrics"]
    )

    return {
        "server": metrics_result["server"],
        **prediction
    }

# Forecasting dashboard APIs
@app.get("/forecast/summary")
def forecast_summary_route():
    return get_forecast_summary()


@app.get("/forecast/history")
def forecast_history_route(
    server_id: str | None = None,
    hours: int = 24,
):
    if hours < 1 or hours > 168:
        raise HTTPException(
            status_code=400,
            detail="Hours must be between 1 and 168."
        )

    result = get_forecast_history(server_id, hours)

    if server_id and result["count"] == 0:
        with get_connection() as connection:
            server = connection.execute(
                "SELECT server_id FROM servers WHERE server_id = ?",
                (server_id,),
            ).fetchone()

        if server is None:
            raise HTTPException(
                status_code=404,
                detail="Server not found."
            )

    return result


@app.get("/forecast/alerts")
def forecast_alerts_route(status: str | None = None):
    try:
        return get_forecast_alerts(status)
    except ValueError as error:
        raise HTTPException(
            status_code=400,
            detail=str(error)
        ) from error


@app.put("/forecast/alerts/{alert_id}/acknowledge")
def acknowledge_forecast_alert_route(
    alert_id: str,
    data: AcknowledgmentRequest,
):
    result = acknowledge_forecast_alert(
        alert_id,
        data.acknowledged_by,
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Active forecast alert not found."
        )

    return {
        "message": "Forecast alert acknowledged.",
        "alert": result,
    }


# Retrieve server-specific incidents
@app.get("/server-incidents")
def list_server_incidents():
    sync_server_availability_incidents()
    return get_server_incidents()


# Rule-based incident correlation
@app.get("/server-incidents/correlations")
def get_server_incident_correlations():
    sync_server_availability_incidents()

    incident_data = get_server_incidents()

    return correlate_incidents(
        incident_data["incidents"]
    )

# AI-powered root cause analysis
@app.post("/server-incidents/{incident_id}/analyze")
def analyze_server_incident_route(incident_id: str):

    sync_server_availability_incidents()

    incident_data = get_server_incidents()

    incident = next(
        (
            item for item in incident_data["incidents"]
            if item["incident_id"] == incident_id
        ),
        None
    )

    if incident is None:
        raise HTTPException(
            status_code=404,
            detail="Server incident not found"
        )

    metrics_result = get_server_metrics(
        incident["server_id"],
        limit=20
    )

    if metrics_result is None:
        raise HTTPException(
            status_code=404,
            detail="Server not found"
        )

    related_incidents = [
        item
        for item in incident_data["incidents"]
        if item["server_id"] == incident["server_id"]
        and item["incident_id"] != incident_id
    ][:8]

    result = analyze_incident(
        incident,
        metrics_result["metrics"],
        related_incidents
    )

    return {
        "application": "CloudPilot AI",
        "incident_id": incident_id,
        "server": metrics_result["server"],
        "metrics_analyzed": metrics_result["count"],
        "related_incidents_count": len(related_incidents),
        **result
    }


# Acknowledge a server incident
@app.put("/server-incidents/{incident_id}/acknowledge")
def acknowledge_server_incident_route(
    incident_id: str,
    data: AcknowledgmentRequest
):
    result = acknowledge_server_incident(
        incident_id,
        data.acknowledged_by
    )

    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Server incident not found"
        )

    return result


# Reopen a server incident
@app.delete("/server-incidents/{incident_id}/acknowledgment")
def reopen_server_incident_route(incident_id: str):
    if not reopen_server_incident(incident_id):
        raise HTTPException(
            status_code=404,
            detail="Server incident not found"
        )

    return {
        "message": "Server incident acknowledgment removed",
        "incident_id": incident_id,
        "acknowledged": False
    }

# ============================================================
# Administrator Authentication
# ============================================================

def _refresh_mfa_identity(identity):
    """Revalidate the password-stage identity before issuing a session."""
    from src.api.auth import get_auth_config

    if identity.get("role") == "SUPER_ADMIN":
        configured_username = get_auth_config()[0]
        if identity.get("username") != configured_username:
            raise HTTPException(401, "Super Admin identity changed. Sign in again.")
        return {
            "username": configured_username,
            "user_id": None,
            "role": "SUPER_ADMIN",
            "session_version": None,
            "force_password_change": False,
        }

    from src.api.rbac_manager import get_user_for_auth

    user_id = identity.get("user_id")
    user = get_user_for_auth(user_id) if user_id else None

    if (
        not user
        or user.get("status") != "ACTIVE"
        or user.get("role") != identity.get("role")
        or user.get("session_version") != identity.get("session_version")
    ):
        raise HTTPException(401, "Account changed or was disabled. Sign in again.")

    return {
        "username": user["display_name"],
        "user_id": user["user_id"],
        "role": user["role"],
        "session_version": user["session_version"],
        "force_password_change": bool(user["force_password_change"]),
    }


def _complete_identity_login(identity, request):
    """Issue normal session cookies only after all required factors pass."""
    token, csrf_token = create_identity_access_token(identity)

    if identity["role"] == "SUPER_ADMIN":
        permissions = ["*"]
        direct_permissions = ["*"]
        groups = []
    else:
        from src.api.rbac_manager import (
            get_effective_permissions,
            get_permissions,
            get_user_groups,
            record_user_login,
        )
        record_user_login(identity["user_id"])
        permissions = get_effective_permissions(identity["user_id"])
        direct_permissions = get_permissions(identity["user_id"])
        groups = (
            []
            if identity["role"] == "OWNER"
            else get_user_groups(identity, identity["user_id"])["groups"]
        )

    login_rate_limiter.record_success(
        request.client.host if request.client else "unknown"
    )

    record_audit_event(
        "LOGIN_SUCCEEDED",
        "SUCCESS",
        source_ip=request.client.host if request.client else None,
        actor=identity.get("user_id") or identity["username"],
        details={"role": identity["role"]},
    )

    response = JSONResponse({
        "authenticated": True,
        "username": identity["username"],
        "user_id": identity.get("user_id"),
        "role": identity["role"],
        "permissions": permissions,
        "direct_permissions": direct_permissions,
        "groups": groups,
        "force_password_change": identity.get("force_password_change", False),
    })
    set_auth_cookies(response, token, csrf_token)
    return response


@app.post("/auth/login")
def admin_login(data: AdminLoginRequest, request: Request):
    validate_login_origin(request)

    client_ip = request.client.host if request.client else "unknown"

    if login_rate_limiter.is_locked(client_ip):
        record_audit_event(
            "LOGIN_RATE_LIMITED", "BLOCKED",
            source_ip=client_ip, actor=data.username,
            severity="WARNING",
        )
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts. Try again later.",
        )

    identity = authenticate_identity(data.username, data.password)

    if not identity:
        login_rate_limiter.record_failure(client_ip)
        record_audit_event(
            "LOGIN_FAILED", "FAILURE",
            source_ip=client_ip, actor=data.username,
            severity="WARNING",
        )
        raise HTTPException(
            status_code=401,
            detail="Invalid username or password",
        )

    from src.api.mfa import get_mfa_status, create_login_challenge
    from src.api.session_settings import get_mfa_enforcement_enabled

    mfa_status = get_mfa_status(identity)
    enforcement_enabled = get_mfa_enforcement_enabled()

    if enforcement_enabled and not mfa_status["enabled"]:
        record_audit_event(
            "LOGIN_MFA_REQUIRED", "BLOCKED",
            source_ip=client_ip, actor=data.username,
            severity="WARNING",
        )
        raise HTTPException(
            status_code=403,
            detail="MFA enrollment is required by your administrator.",
        )

    if mfa_status["enabled"]:
        record_audit_event(
            "LOGIN_MFA_CHALLENGE", "PENDING",
            source_ip=client_ip, actor=data.username,
        )
        return JSONResponse(create_login_challenge(identity))

    return _complete_identity_login(identity, request)

@app.post("/auth/guest-login")
def guest_login(data: GuestLoginRequest, request: Request):
    validate_login_origin(request)

    client_ip = request.client.host if request.client else "unknown"

    if login_rate_limiter.is_locked(client_ip):
        record_audit_event(
            "GUEST_LOGIN_RATE_LIMITED",
            "BLOCKED",
            source_ip=client_ip,
            severity="WARNING",
        )
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts. Try again later.",
        )

    from src.api.guest_access import (
        authenticate_guest,
        get_guest_permissions,
    )

    guest = authenticate_guest(data.access_key)

    if not guest:
        login_rate_limiter.record_failure(client_ip)
        record_audit_event(
            "GUEST_LOGIN_FAILED",
            "FAILURE",
            source_ip=client_ip,
            severity="WARNING",
        )
        raise HTTPException(
            status_code=401,
            detail="Invalid, scheduled, expired, or revoked guest access key",
        )

    login_rate_limiter.record_success(client_ip)

    identity = {
        "username": guest["display_name"],
        "user_id": None,
        "guest_id": guest["guest_id"],
        "role": "GUEST",
        "session_version": guest["session_version"],
        "expires_at": guest["expires_at"],
    }

    permissions = get_guest_permissions(guest["guest_id"])

    record_audit_event(
        "GUEST_LOGIN_SUCCEEDED",
        "SUCCESS",
        source_ip=client_ip,
        actor=guest["guest_id"],
        details={"role": "GUEST"},
    )

    token, csrf_token = create_identity_access_token(identity)

    response = JSONResponse({
        "authenticated": True,
        "username": guest["display_name"],
        "user_id": None,
        "guest_id": guest["guest_id"],
        "role": "GUEST",
        "permissions": permissions,
        "direct_permissions": permissions,
        "groups": [],
        "force_password_change": False,
    })

    set_auth_cookies(response, token, csrf_token)
    return response


@app.get("/auth/me")
def admin_session(request: Request):
    identity = request.state.current_user

    if identity["role"] == "SUPER_ADMIN":
        permissions = ["*"]
    elif identity["role"] == "GUEST":
        from src.api.guest_access import get_guest_permissions

        permissions = get_guest_permissions(identity["guest_id"])
        direct_permissions = permissions
        groups = []
    else:
        from src.api.rbac_manager import (
            get_effective_permissions,
            get_permissions,
            get_user_groups,
        )
        permissions = get_effective_permissions(identity["user_id"])
        direct_permissions = get_permissions(identity["user_id"])

        # Owners do not inherit permissions from groups.
        if identity["role"] == "OWNER":
            groups = []
        else:
            groups = get_user_groups(
                identity, identity["user_id"]
            )["groups"]

    if identity["role"] == "SUPER_ADMIN":
        direct_permissions = ["*"]
        groups = []

    return {
        "authenticated": True,
        "username": identity["username"],
        "user_id": identity.get("user_id"),
        "role": identity["role"],
        "permissions": permissions,
        "direct_permissions": direct_permissions,
        "groups": groups,
        "force_password_change": identity.get("force_password_change", False),
        "expires_at": identity["expires_at"],
    }


@app.post("/auth/mfa/verify")
def verify_mfa_login(data: MFAVerifyRequest, request: Request):
    validate_login_origin(request)

    from src.api.mfa import verify_login_challenge

    client_ip = request.client.host if request.client else "unknown"

    if login_rate_limiter.is_locked(client_ip):
        record_audit_event(
            "MFA_LOGIN_RATE_LIMITED",
            "BLOCKED",
            source_ip=client_ip,
            severity="WARNING",
        )
        raise HTTPException(
            status_code=429,
            detail="Too many failed login attempts. Try again later.",
        )

    try:
        identity, verification_method = verify_login_challenge(
            data.challenge_token, data.code, return_method=True
        )
    except HTTPException as exc:
        login_rate_limiter.record_failure(client_ip)
        record_audit_event(
            "MFA_LOGIN_VERIFICATION",
            "FAILED",
            actor="MFA_LOGIN",
            source_ip=client_ip,
            details={"reason": str(exc.detail)[:120]},
            severity="WARNING",
        )
        raise

    identity = _refresh_mfa_identity(identity)

    # Recheck enrollment after password verification and before session creation.
    from src.api.mfa import get_mfa_status
    if not get_mfa_status(identity)["enabled"]:
        record_audit_event(
            "MFA_LOGIN_VERIFICATION",
            "FAILED",
            actor=identity.get("username"),
            source_ip=client_ip,
            details={"reason": "MFA enrollment no longer enabled"},
            severity="WARNING",
        )
        raise HTTPException(401, "MFA is no longer enabled for this account.")

    record_audit_event(
        "MFA_LOGIN_VERIFICATION",
        "SUCCESS",
        actor=identity.get("username"),
        source_ip=client_ip,
        details={"method": verification_method},
    )

    if verification_method == "recovery_code":
        record_audit_event(
            "MFA_RECOVERY_CODE_USED",
            "SUCCESS",
            actor=identity.get("username"),
            source_ip=client_ip,
            details={"method": "recovery_code"},
            severity="WARNING",
        )

    return _complete_identity_login(identity, request)


@app.get("/auth/mfa/status")
def get_own_mfa_status(request: Request):
    from src.api.mfa import get_mfa_status
    return get_mfa_status(request.state.current_user)


@app.post("/auth/mfa/enroll")
def begin_own_mfa_enrollment(request: Request):
    from src.api.mfa import start_enrollment
    return start_enrollment(request.state.current_user)


@app.post("/auth/mfa/confirm")
def confirm_own_mfa_enrollment(data: MFACodeRequest, request: Request):
    from src.api.mfa import confirm_enrollment

    identity = request.state.current_user
    result = confirm_enrollment(identity, data.code)

    record_audit_event(
        "MFA_ENROLLMENT_COMPLETED",
        "SUCCESS",
        actor=identity.get("username"),
        source_ip=request.client.host if request.client else "unknown",
        details={"recovery_codes_issued": len(result["recovery_codes"])},
    )
    return result


@app.get("/auth/mfa/enforcement")
def get_mfa_enforcement(request: Request):
    if request.state.current_user.get("role") != "SUPER_ADMIN":
        raise HTTPException(403, "Only the Super Admin can manage MFA enforcement.")

    from src.api.session_settings import get_mfa_enforcement_enabled
    return {"enabled": get_mfa_enforcement_enabled()}


@app.put("/auth/mfa/enforcement")
def update_mfa_enforcement(data: MFAEnforcementRequest, request: Request):
    if request.state.current_user.get("role") != "SUPER_ADMIN":
        raise HTTPException(403, "Only the Super Admin can manage MFA enforcement.")

    from src.api.session_settings import (
        get_mfa_enforcement_enabled,
        set_mfa_enforcement_enabled,
    )

    if data.enabled:
        from src.api.auth import get_auth_config
        from src.api.mfa import get_mfa_status
        from src.api.rbac_manager import get_user_for_auth

        configured_username = get_auth_config()[0]
        accounts = [{
            "username": configured_username,
            "user_id": None,
            "role": "SUPER_ADMIN",
        }]

        with get_connection() as connection:
            rows = connection.execute("""
                SELECT user_id, display_name, role
                FROM cp_users
                WHERE status = 'ACTIVE' AND deleted_at IS NULL
            """).fetchall()

        accounts.extend({
            "username": row["display_name"],
            "user_id": row["user_id"],
            "role": row["role"],
        } for row in rows)

        unenrolled = [
            account for account in accounts
            if not get_mfa_status(account)["enabled"]
        ]

        if unenrolled:
            raise HTTPException(
                409,
                detail={
                    "message": "MFA enforcement cannot be enabled until every active account is enrolled.",
                    "unenrolled_accounts": len(unenrolled),
                },
            )

    enabled = set_mfa_enforcement_enabled(data.enabled)
    record_audit_event(
        "MFA_ENFORCEMENT_UPDATED",
        "SUCCESS",
        actor=request.state.current_user.get("username"),
        details={"enabled": enabled},
    )
    return {
        "enabled": enabled,
        "message": "MFA enforcement policy updated.",
    }


@app.get("/auth/session-settings")
def get_admin_session_settings():
    from src.api.session_settings import get_session_duration_minutes

    duration_minutes = get_session_duration_minutes()
    return {
        "duration_hours": duration_minutes // 60,
        "minimum_hours": 1,
        "maximum_hours": 24,
        "applies_to": "new_logins",
    }


@app.put("/auth/session-settings")
def update_admin_session_settings(data: SessionDurationUpdate):
    from src.api.session_settings import set_session_duration_minutes

    duration_minutes = set_session_duration_minutes(
        data.duration_hours * 60
    )
    return {
        "duration_hours": duration_minutes // 60,
        "message": (
            "Session duration updated. The new duration applies "
            "to future logins; existing sessions retain their expiry."
        ),
        "applies_to": "new_logins",
    }


@app.post("/auth/change-password")
def change_password(data: PasswordChangeRequest, request: Request):
    identity = request.state.current_user

    if identity["role"] == "SUPER_ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Manage the environment-based Super Admin password through your deployment secrets.",
        )

    from src.api.rbac_manager import (
        get_user_for_auth,
        change_own_password,
    )

    user = get_user_for_auth(identity["user_id"])
    if not user or not password_hash.verify(
        data.current_password, user["password_hash"]
    ):
        raise HTTPException(status_code=400, detail="Current password is incorrect.")

    if data.current_password == data.new_password:
        raise HTTPException(
            status_code=400,
            detail="New password must differ from the current password.",
        )

    change_own_password(
        identity["user_id"],
        password_hash.hash(data.new_password),
    )

    refreshed = get_user_for_auth(identity["user_id"])
    new_identity = {
        "username": refreshed["display_name"],
        "user_id": refreshed["user_id"],
        "role": refreshed["role"],
        "session_version": refreshed["session_version"],
        "force_password_change": False,
    }

    token, csrf_token = create_identity_access_token(new_identity)
    response = JSONResponse({
        "password_changed": True,
        "message": "Password changed successfully.",
    })
    set_auth_cookies(response, token, csrf_token)

    record_audit_event(
        "RBAC_PASSWORD_CHANGED", "SUCCESS",
        actor=identity["user_id"],
    )
    return response


@app.post("/auth/logout")
def admin_logout(request: Request):
    identity = request.state.current_user

    record_audit_event(
        "LOGOUT_SUCCEEDED", "SUCCESS",
        source_ip=request.client.host if request.client else None,
        actor=identity.get("user_id") or identity.get("username"),
    )

    response = JSONResponse({
        "authenticated": False,
        "message": "User logged out",
    })
    clear_auth_cookies(response)
    return response


# ============================================================
# RBAC User Management
# ============================================================

def _rbac_http_error(exc):
    if isinstance(exc, PermissionError):
        raise HTTPException(status_code=403, detail=str(exc))
    if isinstance(exc, ValueError):
        raise HTTPException(status_code=400, detail=str(exc))
    raise exc


@app.get("/admin/guests")
def admin_list_guests(request: Request):
    from src.api.guest_access import list_guests

    try:
        return {"guests": list_guests(request.state.current_user)}
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.post("/admin/guests")
def admin_create_guest(data: GuestCreateRequest, request: Request):
    from src.api.guest_access import create_guest

    try:
        result = create_guest(
            request.state.current_user,
            display_name=data.display_name,
            description=data.description,
            starts_at=data.starts_at,
            expires_at=data.expires_at,
            permissions=data.permissions,
        )
        record_audit_event(
            "GUEST_CREATED",
            "SUCCESS",
            actor=request.state.current_user.get("user_id")
            or request.state.current_user.get("username"),
            details={"guest_id": result["guest_id"]},
        )
        return result
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.patch("/admin/guests/{guest_id}")
def admin_update_guest(
    guest_id: str,
    data: GuestUpdateRequest,
    request: Request,
):
    from src.api.guest_access import update_guest

    try:
        result = update_guest(
            request.state.current_user,
            guest_id,
            **data.model_dump(exclude_unset=True),
        )
        record_audit_event(
            "GUEST_UPDATED",
            "SUCCESS",
            actor=request.state.current_user.get("user_id")
            or request.state.current_user.get("username"),
            details={"guest_id": guest_id},
        )
        return result
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.post("/admin/guests/{guest_id}/revoke")
def admin_revoke_guest(guest_id: str, request: Request):
    from src.api.guest_access import revoke_guest

    result = revoke_guest(request.state.current_user, guest_id)
    record_audit_event(
        "GUEST_REVOKED",
        "SUCCESS",
        actor=request.state.current_user.get("user_id")
        or request.state.current_user.get("username"),
        details={"guest_id": guest_id},
        severity="WARNING",
    )
    return result


@app.post("/admin/guests/{guest_id}/regenerate-key")
def admin_regenerate_guest_key(guest_id: str, request: Request):
    from src.api.guest_access import regenerate_guest_key

    result = regenerate_guest_key(request.state.current_user, guest_id)
    record_audit_event(
        "GUEST_KEY_REGENERATED",
        "SUCCESS",
        actor=request.state.current_user.get("user_id")
        or request.state.current_user.get("username"),
        details={"guest_id": guest_id},
        severity="WARNING",
    )
    return result


@app.get("/admin/recycle-bin")
def admin_list_recycle_bin(request: Request):
    from src.api.rbac_manager import list_recycle_bin
    try:
        return list_recycle_bin(request.state.current_user)
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.post("/admin/recycle-bin/users/{user_id}/restore")
def admin_restore_recycle_bin_user(user_id: str, request: Request):
    from src.api.rbac_manager import restore_recycle_bin_user
    try:
        return restore_recycle_bin_user(request.state.current_user, user_id)
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.post("/admin/recycle-bin/groups/{group_id}/restore")
def admin_restore_recycle_bin_group(group_id: str, request: Request):
    from src.api.rbac_manager import restore_recycle_bin_group
    try:
        return restore_recycle_bin_group(request.state.current_user, group_id)
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.delete("/admin/recycle-bin/users/{user_id}")
def admin_purge_recycle_bin_user(user_id: str, request: Request):
    from src.api.rbac_manager import purge_recycle_bin_item
    try:
        return purge_recycle_bin_item(
            request.state.current_user, "users", user_id
        )
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.delete("/admin/recycle-bin/groups/{group_id}")
def admin_purge_recycle_bin_group(group_id: str, request: Request):
    from src.api.rbac_manager import purge_recycle_bin_item
    try:
        return purge_recycle_bin_item(
            request.state.current_user, "groups", group_id
        )
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.get("/admin/users")
def admin_list_users(request: Request):

    from src.api.rbac_manager import list_users

    try:
        return {"users": list_users(request.state.current_user)}
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.post("/admin/users")
def admin_create_user(data: UserCreateRequest, request: Request):
    from src.api.rbac_manager import create_user

    actor = request.state.current_user

    from src.api.session_settings import get_mfa_enforcement_enabled
    if get_mfa_enforcement_enabled():
        raise HTTPException(
            409,
            "Temporarily disable MFA enforcement before creating accounts. "
            "Enroll the new account, then re-enable enforcement.",
        )

    owner_id = data.owner_id

    if actor["role"] == "OWNER":
        owner_id = actor["user_id"]

    try:
        user = create_user(
            actor=actor,
            display_name=data.display_name,
            password_hash=password_hash.hash(data.password),
            role=data.role,
            permissions=data.permissions,
            owner_id=owner_id,
        )
        return {
            "user": user,
            "message": "Account created. The user must change the temporary password at first login.",
        }
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.patch("/admin/users/{user_id}")
def admin_update_user(
    user_id: str, data: UserUpdateRequest, request: Request
):
    from src.api.rbac_manager import update_user

    try:
        user = update_user(
            request.state.current_user,
            user_id,
            display_name=data.display_name,
            permissions=data.permissions,
        )
        return {"user": user}
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.delete("/admin/users/{user_id}")
def admin_delete_user(user_id: str, request: Request):
    from src.api.rbac_manager import delete_user
    try:
        return delete_user(request.state.current_user, user_id)
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.put("/admin/users/{user_id}/status")

def admin_update_user_status(
    user_id: str, data: UserStatusRequest, request: Request
):
    from src.api.rbac_manager import set_user_status

    try:
        return set_user_status(
            request.state.current_user, user_id, data.active
        )
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.post("/admin/users/{user_id}/reset-password")
def admin_reset_user_password(
    user_id: str, data: UserPasswordResetRequest, request: Request
):
    from src.api.rbac_manager import reset_user_password

    try:
        return reset_user_password(
            request.state.current_user,
            user_id,
            password_hash.hash(data.new_password),
        )
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.delete("/admin/users/{user_id}/sessions")
def admin_revoke_user_sessions(user_id: str, request: Request):
    from src.api.rbac_manager import revoke_user_sessions

    try:
        return revoke_user_sessions(request.state.current_user, user_id)
    except (PermissionError, ValueError) as exc:
        _rbac_http_error(exc)


@app.get("/admin/users/{user_id}/audit-events")
def admin_user_audit_events(user_id: str, request: Request):
    from src.api.rbac_manager import get_user

    actor = request.state.current_user
    target = get_user(user_id)

    if not target:
        raise HTTPException(status_code=404, detail="User not found.")

    if actor["role"] == "OWNER":
        if target["role"] != "USER" or target["owner_id"] != actor["user_id"]:
            raise HTTPException(status_code=403, detail="Access denied.")
    elif actor["role"] != "SUPER_ADMIN":
        raise HTTPException(status_code=403, detail="Access denied.")

    return get_audit_events(actor=user_id)


# ============================================================

# ============================================================
# RBAC Group Management
# ============================================================

@app.get("/admin/groups")
def admin_list_groups(request: Request):
    from src.api.rbac_manager import list_groups
    return list_groups(request.state.current_user)


@app.post("/admin/groups")
def admin_create_group(data: GroupCreateRequest, request: Request):
    from src.api.rbac_manager import create_group
    try:
        return create_group(
            request.state.current_user, data.name,
            data.description, data.permissions,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/admin/groups/{group_id}")
def admin_get_group(group_id: str, request: Request):
    from src.api.rbac_manager import get_group
    try:
        return get_group(request.state.current_user, group_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.patch("/admin/groups/{group_id}")
def admin_update_group(
    group_id: str, data: GroupUpdateRequest, request: Request
):
    from src.api.rbac_manager import update_group
    try:
        return update_group(
            request.state.current_user, group_id,
            data.name, data.description, data.permissions,
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.put("/admin/groups/{group_id}/status")
def admin_group_status(
    group_id: str, data: GroupStatusRequest, request: Request
):
    from src.api.rbac_manager import set_group_status
    try:
        return set_group_status(
            request.state.current_user, group_id, data.active
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.delete("/admin/groups/{group_id}")
def admin_delete_group(group_id: str, request: Request):
    from src.api.rbac_manager import delete_group
    try:
        return delete_group(request.state.current_user, group_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@app.post("/admin/groups/{group_id}/members")
def admin_add_group_member(
    group_id: str, data: GroupMemberRequest, request: Request
):
    from src.api.rbac_manager import add_group_member
    try:
        return add_group_member(
            request.state.current_user, group_id, data.user_id
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.delete("/admin/groups/{group_id}/members/{user_id}")
def admin_remove_group_member(
    group_id: str, user_id: str, request: Request
):
    from src.api.rbac_manager import remove_group_member
    try:
        return remove_group_member(
            request.state.current_user, group_id, user_id
        )
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@app.get("/admin/users/{user_id}/groups")
def admin_get_user_groups(user_id: str, request: Request):
    from src.api.rbac_manager import get_user_groups
    try:
        return get_user_groups(request.state.current_user, user_id)
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))



# Service Availability Monitoring
# ============================================================

from src.api.notifications_routes import router as notifications_router
from src.api.service_routes import router as service_router

app.include_router(service_router)
app.include_router(notifications_router)


@app.get("/infrastructure/summary")
def infrastructure_summary():
    return get_infrastructure_summary()


@app.get("/infrastructure/components")
def infrastructure_components(
    server_id: str | None = None,
    component_type: str | None = None,
):
    return {
        "components": get_infrastructure_components(
            server_id=server_id,
            component_type=component_type,
        )
    }


@app.get("/infrastructure/changes")
def infrastructure_changes(limit: int = 100):
    safe_limit = get_infrastructure_change_limit(limit)
    return {"changes": get_infrastructure_changes(safe_limit)}


@app.get("/infrastructure/topology")
def infrastructure_topology():
    return get_infrastructure_topology()


@app.get("/infrastructure/drift")
def infrastructure_drift():
    return get_infrastructure_drift()


@app.get("/infrastructure/health")
def infrastructure_health():
    return get_infrastructure_health()


@app.get("/infrastructure/impact")
def infrastructure_impact(window_minutes: int = 15):
    return get_infrastructure_change_impact(window_minutes)


@app.get("/infrastructure/blast-radius/{component_id}")
def infrastructure_blast_radius(component_id: str, max_depth: int = 4):
    from src.api.infrastructure_manager import get_infrastructure_blast_radius
    return get_infrastructure_blast_radius(component_id, max_depth)


@app.get("/observability/summary")
def observability_summary():
    api = get_request_summary()
    backup = get_backup_health()
    # Live fleet health must come from freshness-validated persisted data.
    containers = get_latest_container_snapshots()

    # Expected authentication, not-found, validation and rate-limit
    # responses are reported separately, not treated as infrastructure
    # degradation. Unexpected 4xx and 5xx responses reduce the API score.
    server_penalty = min(70, api["server_error_rate_percent"] * 10)
    client_penalty = min(
        30, api["unexpected_client_error_rate_percent"] * 2
    )
    api_score = max(0, round(100 - server_penalty - client_penalty))
    backup_score = 100 if backup["status"] == "HEALTHY" else 0

    if containers["status"] == "HEALTHY":
        container_score = 100
    elif containers["status"] == "UNKNOWN":
        container_score = 50
    else:
        container_score = 0

    readiness_score = round(
        api_score * 0.40
        + backup_score * 0.30
        + container_score * 0.30
    )

    if readiness_score >= 90:
        readiness_status = "HEALTHY"
    elif readiness_score >= 70:
        readiness_status = "WARNING"
    else:
        readiness_status = "DEGRADED"

    deployment_status = (
        "WARNING"
        if backup["status"] != "HEALTHY"
        or containers["status"] not in ("HEALTHY", "UNKNOWN")
        or api["server_error_rate_percent"] >= 5
        or api["unexpected_client_error_rate_percent"] >= 5
        else "HEALTHY"
    )

    return {
        "api": api,
        "backup": backup,
        "containers": containers,
        "readiness": {
            "score": readiness_score,
            "status": readiness_status,
            "components": {
                "api": {"score": api_score, "weight_percent": 40},
                "backup": {"score": backup_score, "weight_percent": 30},
                "containers": {
                    "score": container_score,
                    "weight_percent": 30,
                },
            },
            "method": (
                "Weighted operational indicator: API 40%, backup 30%, "
                "containers 30%. API score decreases with 5xx and "
                "unexpected 4xx responses. Expected authentication, "
                "not-found, validation and rate-limit responses are "
                "reported separately. UNKNOWN containers receive 50."
            ),
        },
        "deployment": {"status": deployment_status},
    }


@app.get("/search")
def global_search(q: str):
    """Read-only administrator search across servers, incidents and containers."""
    query = str(q or "").strip()

    if len(query) < 2:
        raise HTTPException(
            status_code=422,
            detail="Search query must contain at least 2 characters",
        )
    if len(query) > 100:
        raise HTTPException(
            status_code=422,
            detail="Search query must not exceed 100 characters",
        )

    needle = query.casefold()
    results = []
    seen = set()

    def matches(*values):
        return any(
            needle in str(value or "").casefold()
            for value in values
        )

    def add(kind, identifier, title, description, target):
        key = (kind, str(identifier))
        if key in seen or len(results) >= 20:
            return
        seen.add(key)
        results.append({
            "type": kind,
            "id": str(identifier),
            "title": str(title or "Unnamed"),
            "description": str(description or ""),
            "target": target,
        })

    servers_payload = get_servers()
    servers = (
        servers_payload.get("servers", [])
        if isinstance(servers_payload, dict)
        else servers_payload
    )

    for server in servers or []:
        if matches(
            server.get("hostname"),
            server.get("ip_address"),
            server.get("server_id"),
            server.get("environment"),
            server.get("server_group"),
        ):
            add(
                "Server",
                server.get("server_id"),
                server.get("hostname"),
                f'{server.get("ip_address", "No IP")} · '
                f'{server.get("status", "UNKNOWN")} · '
                f'{server.get("environment", "Unassigned")}',
                "Servers",
            )

    server_incident_payload = get_server_incidents()
    server_incidents = (
        server_incident_payload.get("incidents", [])
        if isinstance(server_incident_payload, dict)
        else []
    )

    for incident in server_incidents:
        if matches(
            incident.get("hostname"),
            incident.get("component"),
            incident.get("message"),
            incident.get("severity"),
            incident.get("status"),
            incident.get("incident_id"),
        ):
            add(
                "Server incident",
                incident.get("incident_id"),
                incident.get("component") or "Server incident",
                f'{incident.get("hostname", "Unknown server")} · '
                f'{incident.get("severity", "UNKNOWN")} · '
                f'{incident.get("status", "UNKNOWN")} · '
                f'{incident.get("message", "")}',
                "Incidents",
            )

    snapshot_payload = get_latest_container_snapshots()
    containers = (
        snapshot_payload.get("containers", [])
        if isinstance(snapshot_payload, dict)
        else []
    )

    for container in containers:
        if matches(
            container.get("container_name"),
            container.get("name"),
            container.get("container_id"),
            container.get("image"),
            container.get("server_id"),
            container.get("state"),
            container.get("health"),
        ):
            container_id = (
                container.get("container_id")
                or container.get("id")
                or container.get("name")
            )
            add(
                "Container",
                container_id,
                container.get("container_name")
                or container.get("name")
                or container_id,
                f'{container.get("image", "Unknown image")} · '
                f'{container.get("state", "UNKNOWN")} · '
                f'Server {container.get("server_id", "unknown")}',
                "Observability",
            )

    container_incident_payload = get_container_incidents()
    container_incidents = (
        container_incident_payload.get("incidents", [])
        if isinstance(container_incident_payload, dict)
        else []
    )

    for incident in container_incidents:
        if matches(
            incident.get("container_name"),
            incident.get("component"),
            incident.get("message"),
            incident.get("severity"),
            incident.get("status"),
            incident.get("incident_id"),
        ):
            add(
                "Container incident",
                incident.get("incident_id"),
                incident.get("container_name") or "Container incident",
                f'{incident.get("severity", "UNKNOWN")} · '
                f'{incident.get("status", "UNKNOWN")} · '
                f'{incident.get("message", "")}',
                "Observability",
            )

    return {
        "query": query,
        "count": len(results),
        "results": results,
    }


@app.get("/security/audit-events")
def security_audit_events(
    request: Request,
    limit: int = 100,
    event_type: str | None = None,
    outcome: str | None = None,
    severity: str | None = None,
    actor: str | None = None,
):
    identity = getattr(request.state, "current_user", None)
    if not identity or identity.get("role") != "SUPER_ADMIN":
        raise HTTPException(
            status_code=403,
            detail="Only the Super Admin can access the global security audit feed",
        )

    return get_audit_events(
        limit=limit,
        event_type=event_type,
        outcome=outcome,
        severity=severity,
        actor=actor,
    )


@app.get("/observability/containers")
def observability_containers():
    # Return UNKNOWN when no fresh persisted samples exist.
    return get_latest_container_snapshots()


@app.get("/observability/containers/{container_id}")
def observability_container_detail(
    container_id: str, server_id: str | None = None
):
    result = get_container_detail(container_id, server_id)
    if result is None:
        raise HTTPException(status_code=404, detail="Container not found")
    return result


@app.get("/observability/containers/{container_id}/history")
def observability_container_history(
    container_id: str,
    server_id: str | None = None,
    hours: int = 24,
):
    return get_container_history(container_id, server_id, hours)


@app.get("/observability/container-incidents")
def observability_container_incidents(
    status: str | None = None,
    server_id: str | None = None,
):
    return get_container_incidents(status, server_id)


@app.put("/observability/container-incidents/{incident_id}/acknowledge")
def acknowledge_container_incident_route(
    incident_id: str,
    data: AcknowledgmentRequest,
):
    result = acknowledge_container_incident(
        incident_id, data.acknowledged_by
    )
    if result is None:
        raise HTTPException(
            status_code=404,
            detail="Active container incident not found",
        )
    return result


@app.delete("/observability/container-incidents/{incident_id}/acknowledgment")
def reopen_container_incident_route(incident_id: str):
    if not reopen_container_incident(incident_id):
        raise HTTPException(
            status_code=404,
            detail="Acknowledged active container incident not found",
        )
    return {
        "incident_id": incident_id,
        "acknowledged": False,
        "message": "Container incident acknowledgment removed",
    }



@app.get("/observability/container-forecasts")
def observability_container_forecasts(
    server_id: str | None = None,
    hours: int = 24,
):
    return get_container_forecasts(server_id, hours)


@app.get("/observability/container-correlations")
def observability_container_correlations(window_minutes: int = 15):
    return get_container_correlations(window_minutes)


@app.get("/observability/backup")
def observability_backup():
    return get_backup_health()


@app.get("/operations/intelligence")
def operations_intelligence():
    from src.api.operations_intelligence_manager import (
        get_operations_intelligence,
    )

    log_incidents = []
    try:
        log_result = get_incidents()
        log_incidents = log_result.get("incidents", [])
    except HTTPException:
        # A missing local log file must not prevent other sources loading.
        pass

    return get_operations_intelligence(log_incidents)


# Operations Intelligence v4: additive lifecycle, recurrence and outcome APIs.
@app.get("/operations/intelligence/v4")
def operations_intelligence_v4():
    from src.api.operations_intelligence_v4 import (
        get_operations_intelligence_v4,
    )
    return get_operations_intelligence_v4()


@app.post("/operations/intelligence/v4/recommendation-outcomes")
async def operations_intelligence_v4_record_outcome(request: Request):
    from src.api.operations_intelligence_v4 import (
        record_recommendation_outcome,
    )

    try:
        payload = await request.json()
        return record_recommendation_outcome(
            recommendation_key=payload.get("recommendation_key"),
            outcome=payload.get("outcome"),
            notes=payload.get("notes"),
            recorded_by=payload.get("recorded_by", "admin"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=400, detail="Invalid outcome request.")


@app.get("/operations/intelligence/v4/timeline")
def operations_intelligence_v4_timeline(limit: int = 250):
    from src.api.operations_intelligence_v4 import (
        get_operations_intelligence_v4,
    )
    result = get_operations_intelligence_v4()
    limit = max(1, min(int(limit), 500))
    timeline = result["lifecycle"]["timeline"][:limit]
    return {"count": len(timeline), "events": timeline}
