"""Persistent notification management."""

import json
import uuid
from datetime import datetime, timedelta, timezone

from src.api.database import get_connection


ALLOWED_SEVERITIES = {
    "CRITICAL", "HIGH", "MEDIUM", "WARNING", "INFO", "LOW"
}


def create_notification(
    connection,
    source_type,
    source_id,
    event_type,
    title,
    message,
    severity="INFO",
    created_at=None,
):
    """Create a notification once for a source event."""

    timestamp = created_at or datetime.now(timezone.utc).isoformat()

    cursor = connection.execute("""
        INSERT INTO notifications (
            notification_id, source_type, source_id, event_type,
            title, message, severity, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ON CONFLICT(source_type, source_id, event_type) DO NOTHING
    """, (
        str(uuid.uuid4()), source_type, source_id, event_type,
        title, message, severity, timestamp,
    ))

    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=90)
    ).isoformat()

    connection.execute(
        "DELETE FROM notifications WHERE created_at < ?",
        (cutoff,),
    )

    return cursor.rowcount > 0


def backfill_active_notifications(connection):
    """Backfill recent active incidents and forecast alerts idempotently."""

    cutoff = (
        datetime.now(timezone.utc) - timedelta(days=90)
    ).isoformat()

    created_count = 0

    server_incidents = connection.execute("""
        SELECT
            i.incident_id, i.server_id, i.component, i.severity,
            i.message, i.first_observed,
            COALESCE(s.hostname, i.server_id) AS hostname
        FROM server_incidents i
        LEFT JOIN servers s ON s.server_id = i.server_id
        WHERE i.status = 'ACTIVE'
          AND i.first_observed >= ?
    """, (cutoff,)).fetchall()

    for incident in server_incidents:
        if create_notification(
            connection=connection,
            source_type="SERVER_INCIDENT",
            source_id=incident["incident_id"],
            event_type="CREATED",
            title=f"Server incident: {incident['component']}",
            message=f"{incident['hostname']}: {incident['message']}",
            severity=incident["severity"],
            created_at=incident["first_observed"],
        ):
            created_count += 1

    forecast_alerts = connection.execute("""
        SELECT
            a.alert_id, a.server_id, a.component, a.severity,
            a.message, a.created_at,
            COALESCE(s.hostname, a.server_id) AS hostname
        FROM forecast_alerts a
        LEFT JOIN servers s ON s.server_id = a.server_id
        WHERE a.status IN ('ACTIVE', 'ACKNOWLEDGED')
          AND a.created_at >= ?
    """, (cutoff,)).fetchall()

    for alert in forecast_alerts:
        if create_notification(
            connection=connection,
            source_type="FORECAST_ALERT",
            source_id=alert["alert_id"],
            event_type="CREATED",
            title=f"Forecast alert: {alert['component']}",
            message=f"{alert['hostname']}: {alert['message']}",
            severity=alert["severity"],
            created_at=alert["created_at"],
        ):
            created_count += 1

    return created_count


def list_notifications(
    limit=50,
    offset=0,
    unread_only=False,
    read_only=False,
    severity=None,
    source_type=None,
    enabled_severities=None,
):
    """Return filtered notifications and pagination metadata."""

    conditions = []
    parameters = []

    if unread_only:
        conditions.append("is_read = 0")
    elif read_only:
        conditions.append("is_read = 1")

    if severity:
        conditions.append("UPPER(severity) = ?")
        parameters.append(severity.upper())

    if source_type:
        conditions.append("UPPER(source_type) = ?")
        parameters.append(source_type.upper())

    if enabled_severities is not None:
        if not enabled_severities:
            conditions.append("1 = 0")
        else:
            placeholders = ",".join("?" for _ in enabled_severities)
            conditions.append(f"UPPER(severity) IN ({placeholders})")
            parameters.extend(
                item.upper() for item in enabled_severities
            )

    where_clause = (
        "WHERE " + " AND ".join(conditions)
        if conditions else ""
    )

    with get_connection() as connection:
        total = connection.execute(
            f"SELECT COUNT(*) AS total FROM notifications {where_clause}",
            parameters,
        ).fetchone()["total"]

        rows = connection.execute(f"""
            SELECT *
            FROM notifications
            {where_clause}
            ORDER BY created_at DESC, notification_id DESC
            LIMIT ? OFFSET ?
        """, (*parameters, limit, offset)).fetchall()

    notifications = [dict(row) for row in rows]

    return {
        "notifications": notifications,
        "total": total,
        "limit": limit,
        "offset": offset,
        "has_more": offset + len(notifications) < total,
    }


def get_unread_count():
    with get_connection() as connection:
        row = connection.execute("""
            SELECT COUNT(*) AS total
            FROM notifications
            WHERE is_read = 0
        """).fetchone()

    return row["total"]


def mark_notification_read(notification_id):
    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute("""
            UPDATE notifications
            SET is_read = 1, read_at = ?
            WHERE notification_id = ?
              AND is_read = 0
        """, (timestamp, notification_id))

        exists = connection.execute("""
            SELECT notification_id
            FROM notifications
            WHERE notification_id = ?
        """, (notification_id,)).fetchone()

    return exists is not None


def mark_all_notifications_read():
    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE notifications
            SET is_read = 1, read_at = ?
            WHERE is_read = 0
        """, (timestamp,))

    return cursor.rowcount


def delete_notification(notification_id):
    with get_connection() as connection:
        cursor = connection.execute("""
            DELETE FROM notifications
            WHERE notification_id = ?
        """, (notification_id,))

    return cursor.rowcount > 0


def clear_read_notifications():
    with get_connection() as connection:
        cursor = connection.execute("""
            DELETE FROM notifications
            WHERE is_read = 1
        """)

    return cursor.rowcount


def get_notification_preferences():
    with get_connection() as connection:
        row = connection.execute("""
            SELECT enabled_severities_json, updated_at
            FROM notification_preferences
            WHERE preference_id = 'default'
        """).fetchone()

    if row is None:
        return {
            "enabled_severities": sorted(ALLOWED_SEVERITIES),
            "updated_at": None,
        }

    try:
        severities = json.loads(row["enabled_severities_json"])
    except (TypeError, ValueError):
        severities = sorted(ALLOWED_SEVERITIES)

    return {
        "enabled_severities": severities,
        "updated_at": row["updated_at"],
    }


def update_notification_preferences(severities):
    normalized = sorted({
        item.upper() for item in severities
    })

    if not normalized:
        raise ValueError("At least one severity must be enabled.")

    invalid = set(normalized) - ALLOWED_SEVERITIES
    if invalid:
        raise ValueError(
            f"Unsupported severities: {', '.join(sorted(invalid))}"
        )

    timestamp = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute("""
            UPDATE notification_preferences
            SET enabled_severities_json = ?,
                updated_at = ?
            WHERE preference_id = 'default'
        """, (json.dumps(normalized), timestamp))

    return get_notification_preferences()
