from src.agent.incident_predictor import predict_server_incident
from src.api.forecast_manager import (
    process_server_forecast,
    get_forecast_summary,
    get_forecast_history,
    get_forecast_alerts,
    acknowledge_forecast_alert,
)
import os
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

from pydantic import BaseModel, Field

from src.api.database import (
    initialize_database,
    get_all_acknowledgments,
    save_acknowledgment,
    remove_acknowledgment,
    get_connection
)

from pathlib import Path

from fastapi import FastAPI, HTTPException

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

class AcknowledgmentRequest(BaseModel):
    acknowledged_by: str = Field(min_length=1, max_length=100)

class ServerMetadataUpdate(BaseModel):
    environment: str = Field(
        pattern="^(Development|Staging|Production|Unassigned)$"
    )
    server_group: str = Field(
        min_length=1,
        max_length=80,
        strip_whitespace=True
    )


class ServerHeartbeat(BaseModel):
    server_id: str
    hostname: str
    ip_address: str
    platform: str
    agent_version: str
    timestamp: str

    cpu_usage: float = Field(ge=0, le=100)
    memory_usage: float = Field(ge=0, le=100)
    available_memory_mb: float = Field(ge=0)
    disk_usage: float = Field(ge=0, le=100)

    network_sent_bytes: int = Field(ge=0)
    network_recv_bytes: int = Field(ge=0)

    # Optional for compatibility with older monitoring agents
    infrastructure: dict | None = None
    network_diagnostics: dict | None = None

# Project configuration
BASE_DIR = Path(__file__).resolve().parents[2]

LOG_FILE = BASE_DIR / "logs" / "server.log"


# Initialize FastAPI
app = FastAPI(
    title="CloudPilot AI",
    description="AI-powered Cloud Monitoring and Incident Response Assistant",
    version="1.0.0"
)

initialize_database()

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

    network_interfaces = (
        infrastructure.get("network_interfaces", [])
        if infrastructure else []
    )

    heartbeat_result = receive_heartbeat(
        heartbeat_data,
        network_interfaces=network_interfaces,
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
    }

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