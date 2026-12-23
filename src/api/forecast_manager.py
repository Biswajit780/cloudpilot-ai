"""Persistence and early-warning alert management for forecasts."""

import json
import uuid

from datetime import datetime, timezone

from src.api.database import get_connection
from src.api.notification_manager import create_notification
from src.agent.incident_forecaster import forecast_server_resources


ALERT_STATUSES = {
    "CRITICAL",
    "WARNING",
    "APPROACHING_CRITICAL",
}


def process_server_forecast(server_id, metrics):
    """Calculate a forecast, save its snapshot, and maintain alerts."""

    if not metrics:
        return None

    forecast = forecast_server_resources(metrics)

    if forecast["status"] != "ANALYZED":
        return forecast

    timestamp = forecast["generated_at"]

    with get_connection() as connection:

        connection.execute("""
            INSERT INTO forecast_snapshots (
                server_id,
                timestamp,
                risk_score,
                risk_level,
                primary_risk,
                predictions_json
            )
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            server_id,
            timestamp,
            forecast["risk_score"],
            forecast["risk_level"],
            forecast["primary_risk"],
            json.dumps(forecast),
        ))

        for component, prediction in forecast["resources"].items():

            status = prediction["status"]

            if status in ALERT_STATUSES:
                current_value = prediction["current_value"]
                estimated_minutes = prediction["estimated_minutes"]
                threshold = prediction["critical_threshold"]

                if status == "CRITICAL" or (
                    estimated_minutes is not None
                    and estimated_minutes <= 15
                ):
                    severity = "CRITICAL"
                elif estimated_minutes is not None and estimated_minutes <= 30:
                    severity = "HIGH"
                else:
                    severity = "MEDIUM"

                message = (
                    f"{component.upper()} resource risk on server "
                    f"{server_id}: current usage {current_value:.2f}%. "
                    f"Estimated time to {threshold:.0f}% critical threshold: "
                    f"{estimated_minutes:.2f} minutes."
                    if estimated_minutes is not None
                    else (
                        f"{component.upper()} usage is {current_value:.2f}% "
                        f"and has reached the {status.lower()} state."
                    )
                )

                existing = connection.execute("""
                    SELECT alert_id, status
                    FROM forecast_alerts
                    WHERE server_id = ?
                      AND component = ?
                      AND alert_type = 'RESOURCE_EXHAUSTION'
                      AND status IN ('ACTIVE', 'ACKNOWLEDGED')
                    ORDER BY created_at DESC
                    LIMIT 1
                """, (server_id, component)).fetchone()

                if existing:
                    connection.execute("""
                        UPDATE forecast_alerts
                        SET severity = ?,
                            message = ?,
                            current_value = ?,
                            threshold_value = ?,
                            estimated_minutes = ?,
                            updated_at = ?
                        WHERE alert_id = ?
                    """, (
                        severity,
                        message,
                        current_value,
                        threshold,
                        estimated_minutes,
                        timestamp,
                        existing["alert_id"],
                    ))

                else:
                    alert_id = str(uuid.uuid4())

                    connection.execute("""
                        INSERT INTO forecast_alerts (
                            alert_id,
                            server_id,
                            component,
                            alert_type,
                            severity,
                            status,
                            message,
                            current_value,
                            threshold_value,
                            estimated_minutes,
                            created_at,
                            updated_at
                        )
                        VALUES (?, ?, ?, 'RESOURCE_EXHAUSTION',
                                ?, 'ACTIVE', ?, ?, ?, ?, ?, ?)
                    """, (
                        alert_id,
                        server_id,
                        component,
                        severity,
                        message,
                        current_value,
                        threshold,
                        estimated_minutes,
                        timestamp,
                        timestamp,
                    ))

                    create_notification(
                        connection,
                        source_type="FORECAST_ALERT",
                        source_id=alert_id,
                        event_type="CREATED",
                        title=f"Forecast alert: {component}",
                        message=message,
                        severity=severity,
                        created_at=timestamp,
                    )

            elif status == "NORMAL":
                active_alerts = connection.execute("""
                    SELECT alert_id, severity, message
                    FROM forecast_alerts
                    WHERE server_id = ?
                      AND component = ?
                      AND alert_type = 'RESOURCE_EXHAUSTION'
                      AND status IN ('ACTIVE', 'ACKNOWLEDGED')
                """, (
                    server_id,
                    component,
                )).fetchall()

                connection.execute("""
                    UPDATE forecast_alerts
                    SET status = 'RESOLVED',
                        resolved_at = ?,
                        updated_at = ?
                    WHERE server_id = ?
                      AND component = ?
                      AND alert_type = 'RESOURCE_EXHAUSTION'
                      AND status IN ('ACTIVE', 'ACKNOWLEDGED')
                """, (
                    timestamp,
                    timestamp,
                    server_id,
                    component,
                ))

                for alert in active_alerts:
                    create_notification(
                        connection,
                        source_type="FORECAST_ALERT",
                        source_id=alert["alert_id"],
                        event_type="RESOLVED",
                        title=f"Forecast alert resolved: {component}",
                        message=(
                            f"Forecast risk for {component} on server "
                            f"{server_id} has returned to normal. "
                            f"Previous alert: {alert['message']}"
                        ),
                        severity=alert["severity"],
                        created_at=timestamp,
                    )

    return forecast


def get_forecast_summary():
    """Return the latest forecast for each monitored server."""

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT
                f.*,
                s.hostname,
                s.status AS server_status
            FROM forecast_snapshots f
            JOIN servers s ON s.server_id = f.server_id
            WHERE f.snapshot_id = (
                SELECT MAX(latest.snapshot_id)
                FROM forecast_snapshots latest
                WHERE latest.server_id = f.server_id
            )
            ORDER BY f.risk_score DESC
        """).fetchall()

        alert_count = connection.execute("""
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN severity = 'CRITICAL' THEN 1 ELSE 0 END)
                    AS critical,
                SUM(CASE WHEN severity = 'HIGH' THEN 1 ELSE 0 END)
                    AS high
            FROM forecast_alerts
            WHERE status IN ('ACTIVE', 'ACKNOWLEDGED')
        """).fetchone()

    servers = []

    for row in rows:
        item = dict(row)
        item["predictions"] = json.loads(item.pop("predictions_json"))
        servers.append(item)

    return {
        "server_count": len(servers),
        "average_risk_score": round(
            sum(item["risk_score"] or 0 for item in servers)
            / len(servers), 1
        ) if servers else 0,
        "highest_risk": servers[0] if servers else None,
        "servers": servers,
        "alerts": {
            "total": alert_count["total"] or 0,
            "critical": alert_count["critical"] or 0,
            "high": alert_count["high"] or 0,
        },
    }


def get_forecast_history(server_id=None, hours=24):
    """Return historical risk snapshots within the requested time window."""

    hours = max(1, min(int(hours), 168))

    with get_connection() as connection:
        if server_id:
            rows = connection.execute("""
                SELECT
                    f.snapshot_id,
                    f.server_id,
                    s.hostname,
                    f.timestamp,
                    f.risk_score,
                    f.risk_level,
                    f.primary_risk,
                    f.predictions_json
                FROM forecast_snapshots f
                JOIN servers s ON s.server_id = f.server_id
                WHERE f.server_id = ?
                  AND f.timestamp >= datetime('now', ?)
                ORDER BY f.timestamp ASC
            """, (server_id, f"-{hours} hours")).fetchall()
        else:
            rows = connection.execute("""
                SELECT
                    f.snapshot_id,
                    f.server_id,
                    s.hostname,
                    f.timestamp,
                    f.risk_score,
                    f.risk_level,
                    f.primary_risk,
                    f.predictions_json
                FROM forecast_snapshots f
                JOIN servers s ON s.server_id = f.server_id
                WHERE f.timestamp >= datetime('now', ?)
                ORDER BY f.timestamp ASC
            """, (f"-{hours} hours",)).fetchall()

    history = []

    for row in rows:
        item = dict(row)
        item["predictions"] = json.loads(item.pop("predictions_json"))
        history.append(item)

    return {
        "hours": hours,
        "count": len(history),
        "history": history,
    }


def get_forecast_alerts(status=None):
    """Return forecast alerts, optionally filtered by status."""

    allowed_statuses = {
        "ACTIVE",
        "ACKNOWLEDGED",
        "RESOLVED",
    }

    if status:
        status = status.upper()

        if status not in allowed_statuses:
            raise ValueError("Invalid forecast alert status.")

    with get_connection() as connection:
        if status:
            rows = connection.execute("""
                SELECT
                    a.*,
                    s.hostname
                FROM forecast_alerts a
                JOIN servers s ON s.server_id = a.server_id
                WHERE a.status = ?
                ORDER BY a.created_at DESC
            """, (status,)).fetchall()
        else:
            rows = connection.execute("""
                SELECT
                    a.*,
                    s.hostname
                FROM forecast_alerts a
                JOIN servers s ON s.server_id = a.server_id
                ORDER BY
                    CASE a.status
                        WHEN 'ACTIVE' THEN 1
                        WHEN 'ACKNOWLEDGED' THEN 2
                        ELSE 3
                    END,
                    a.created_at DESC
            """).fetchall()

    return {
        "count": len(rows),
        "alerts": [dict(row) for row in rows],
    }


def acknowledge_forecast_alert(alert_id, acknowledged_by):
    """Acknowledge an active forecast alert."""

    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE forecast_alerts
            SET status = 'ACKNOWLEDGED',
                acknowledged_by = ?,
                acknowledged_at = ?,
                updated_at = ?
            WHERE alert_id = ?
              AND status = 'ACTIVE'
        """, (
            acknowledged_by,
            timestamp,
            timestamp,
            alert_id,
        ))

        if cursor.rowcount == 0:
            return None

        row = connection.execute("""
            SELECT *
            FROM forecast_alerts
            WHERE alert_id = ?
        """, (alert_id,)).fetchone()

    return dict(row)
