import uuid
from datetime import datetime, timezone

from src.api.database import get_connection
from src.api.notification_manager import create_notification
from src.api.service_monitor import (
    check_service,
    validate_service_url,
    ServiceCheckError,
)


MIN_INTERVAL_SECONDS = 30
MAX_INTERVAL_SECONDS = 3600

MIN_TIMEOUT_SECONDS = 1
MAX_TIMEOUT_SECONDS = 30

FAILURE_THRESHOLD = 2
RECOVERY_THRESHOLD = 2


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def validate_service_config(
    name,
    url,
    interval_seconds=60,
    timeout_seconds=10,
    expected_status_code=200,
):
    """Validate monitored service configuration."""

    if not isinstance(name, str) or not name.strip():
        raise ValueError("Service name is required.")

    if len(name.strip()) > 100:
        raise ValueError("Service name is too long.")

    if (
        isinstance(interval_seconds, bool)
        or not isinstance(interval_seconds, int)
        or not MIN_INTERVAL_SECONDS <= interval_seconds <= MAX_INTERVAL_SECONDS
    ):
        raise ValueError("Interval must be between 30 and 3600 seconds.")

    if (
        isinstance(timeout_seconds, bool)
        or not isinstance(timeout_seconds, (int, float))
        or not MIN_TIMEOUT_SECONDS <= timeout_seconds <= MAX_TIMEOUT_SECONDS
    ):
        raise ValueError("Timeout must be between 1 and 30 seconds.")

    if (
        not isinstance(expected_status_code, int)
        or isinstance(expected_status_code, bool)
        or not 100 <= expected_status_code <= 599
    ):
        raise ValueError("Invalid expected HTTP status code.")

    validate_service_url(url)

    return {
        "name": name.strip(),
        "url": url.strip(),
        "interval_seconds": interval_seconds,
        "timeout_seconds": timeout_seconds,
        "expected_status_code": expected_status_code,
    }


def create_monitored_service(
    name,
    url,
    interval_seconds=60,
    timeout_seconds=10,
    expected_status_code=200,
):
    """Register a new HTTP service for monitoring."""

    config = validate_service_config(
        name,
        url,
        interval_seconds,
        timeout_seconds,
        expected_status_code,
    )

    service_id = str(uuid.uuid4())
    timestamp = utc_now()

    with get_connection() as connection:
        connection.execute("""
            INSERT INTO monitored_services (
                service_id,
                name,
                url,
                interval_seconds,
                timeout_seconds,
                expected_status_code,
                created_at,
                updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            service_id,
            config["name"],
            config["url"],
            config["interval_seconds"],
            config["timeout_seconds"],
            config["expected_status_code"],
            timestamp,
            timestamp,
        ))

    return {
        "service_id": service_id,
        **config,
        "enabled": True,
        "last_status": "UNKNOWN",
        "created_at": timestamp,
    }


def list_monitored_services(enabled_only=False):
    """Return registered monitored services."""

    with get_connection() as connection:
        query = "SELECT * FROM monitored_services"

        if enabled_only:
            query += " WHERE enabled = 1"

        query += " ORDER BY created_at DESC"

        rows = connection.execute(query).fetchall()

    return [dict(row) for row in rows]


def get_monitored_service(service_id):
    """Return one monitored service by ID."""

    with get_connection() as connection:
        row = connection.execute("""
            SELECT *
            FROM monitored_services
            WHERE service_id = ?
        """, (service_id,)).fetchone()

    return dict(row) if row else None


def update_monitored_service(service_id, **updates):
    """Update service configuration."""

    allowed_fields = {
        "name",
        "url",
        "interval_seconds",
        "timeout_seconds",
        "expected_status_code",
        "enabled",
    }

    if not updates or not set(updates).issubset(allowed_fields):
        raise ValueError("Invalid service update fields.")

    existing = get_monitored_service(service_id)

    if existing is None:
        return None

    config = validate_service_config(
        updates.get("name", existing["name"]),
        updates.get("url", existing["url"]),
        updates.get("interval_seconds", existing["interval_seconds"]),
        updates.get("timeout_seconds", existing["timeout_seconds"]),
        updates.get(
            "expected_status_code",
            existing["expected_status_code"],
        ),
    )

    if "enabled" in updates:
        enabled = updates["enabled"]

        if not isinstance(enabled, bool):
            raise ValueError("Enabled must be a boolean.")
    else:
        enabled = bool(existing["enabled"])

    timestamp = utc_now()

    with get_connection() as connection:
        connection.execute("""
            UPDATE monitored_services
            SET name = ?,
                url = ?,
                interval_seconds = ?,
                timeout_seconds = ?,
                expected_status_code = ?,
                enabled = ?,
                updated_at = ?
            WHERE service_id = ?
        """, (
            config["name"],
            config["url"],
            config["interval_seconds"],
            config["timeout_seconds"],
            config["expected_status_code"],
            int(enabled),
            timestamp,
            service_id,
        ))

        # Disabling a service must not leave an outage incident active.
        if not enabled:
            incident = connection.execute("""
                SELECT incident_id
                FROM service_incidents
                WHERE service_id = ? AND status = 'ACTIVE'
            """, (service_id,)).fetchone()

            if incident:
                connection.execute("""
                    UPDATE service_incidents
                    SET status = 'RESOLVED',
                        resolved_at = ?,
                        last_observed = ?,
                        message = 'Monitoring disabled by administrator.',
                        event_count = event_count + 1
                    WHERE incident_id = ?
                """, (
                    timestamp,
                    timestamp,
                    incident["incident_id"],
                ))

                record_service_event(
                    connection,
                    incident["incident_id"],
                    "DISABLED",
                    "Service monitoring disabled; active incident resolved.",
                    timestamp,
                )

    return get_monitored_service(service_id)


def delete_monitored_service(service_id):
    """Delete a monitored service and its related records."""

    with get_connection() as connection:
        cursor = connection.execute("""
            DELETE FROM monitored_services
            WHERE service_id = ?
        """, (service_id,))

    return cursor.rowcount > 0


def record_service_event(
    connection,
    incident_id,
    event_type,
    message,
    timestamp=None,
):
    """Record a service incident timeline event."""

    connection.execute("""
        INSERT INTO service_incident_events (
            event_id,
            incident_id,
            event_type,
            message,
            created_at
        )
        VALUES (?, ?, ?, ?, ?)
    """, (
        str(uuid.uuid4()),
        incident_id,
        event_type,
        message,
        timestamp or utc_now(),
    ))

    notification_events = {
        "CREATED": "CREATED",
        "RECOVERED": "RECOVERED",
        "DISABLED": "RESOLVED",
    }

    notification_event = notification_events.get(event_type)

    if notification_event:
        incident = connection.execute(
            """
            SELECT
                si.incident_id,
                si.severity,
                ms.name
            FROM service_incidents si
            JOIN monitored_services ms
                ON ms.service_id = si.service_id
            WHERE si.incident_id = ?
            """,
            (incident_id,),
        ).fetchone()

        if incident:
            service_name = incident["name"]

            titles = {
                "CREATED": f"Service outage: {service_name}",
                "RECOVERED": f"Service recovered: {service_name}",
                "RESOLVED": f"Service incident resolved: {service_name}",
            }

            create_notification(
                connection,
                source_type="SERVICE_INCIDENT",
                source_id=incident_id,
                event_type=notification_event,
                title=titles[notification_event],
                message=message,
                severity=incident["severity"],
                created_at=timestamp or utc_now(),
            )


def record_service_check(service_id, result):
    """
    Store a health-check result and evaluate outage/recovery state.

    Two consecutive failures create an incident.
    Two consecutive successful checks recover an incident.
    """

    timestamp = result.get("checked_at") or utc_now()
    available = bool(result.get("is_available"))
    status = "UP" if available else "DOWN"

    action = "RECORDED"
    incident_id = None

    with get_connection() as connection:

        service = connection.execute("""
            SELECT *
            FROM monitored_services
            WHERE service_id = ?
        """, (service_id,)).fetchone()

        if service is None:
            raise ValueError("Monitored service not found.")

        if not service["enabled"]:
            raise ValueError("Monitored service is disabled.")

        failure_count = (
            0 if available else service["failure_count"] + 1
        )

        success_count = (
            service["success_count"] + 1 if available else 0
        )

        connection.execute("""
            INSERT INTO service_check_results (
                check_id,
                service_id,
                checked_at,
                status,
                is_available,
                http_status_code,
                response_time_ms,
                error_type,
                error_message
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            str(uuid.uuid4()),
            service_id,
            timestamp,
            status,
            int(available),
            result.get("http_status_code"),
            result.get("response_time_ms"),
            result.get("error_type"),
            result.get("error_message"),
        ))

        connection.execute("""
            UPDATE monitored_services
            SET failure_count = ?,
                success_count = ?,
                last_status = ?,
                last_checked_at = ?,
                last_response_time_ms = ?,
                updated_at = ?
            WHERE service_id = ?
        """, (
            failure_count,
            success_count,
            status,
            timestamp,
            result.get("response_time_ms"),
            timestamp,
            service_id,
        ))

        active_incident = connection.execute("""
            SELECT *
            FROM service_incidents
            WHERE service_id = ?
              AND status = 'ACTIVE'
        """, (service_id,)).fetchone()

        if not available:

            if active_incident:
                incident_id = active_incident["incident_id"]

                message = (
                    f"Service {service['name']} remains unavailable."
                )

                connection.execute("""
                    UPDATE service_incidents
                    SET last_observed = ?,
                        event_count = event_count + 1,
                        message = ?
                    WHERE incident_id = ?
                """, (
                    timestamp,
                    message,
                    incident_id,
                ))

                record_service_event(
                    connection,
                    incident_id,
                    "UPDATED",
                    message,
                    timestamp,
                )

                action = "UPDATED"

            elif failure_count >= FAILURE_THRESHOLD:

                incident_id = str(uuid.uuid4())

                message = (
                    f"Service {service['name']} is unavailable. "
                    f"Expected HTTP {service['expected_status_code']}."
                )

                connection.execute("""
                    INSERT INTO service_incidents (
                        incident_id,
                        service_id,
                        severity,
                        status,
                        message,
                        first_observed,
                        last_observed,
                        event_count
                    )
                    VALUES (?, ?, 'CRITICAL', 'ACTIVE', ?, ?, ?, 2)
                """, (
                    incident_id,
                    service_id,
                    message,
                    timestamp,
                    timestamp,
                ))

                record_service_event(
                    connection,
                    incident_id,
                    "CREATED",
                    message,
                    timestamp,
                )

                action = "CREATED"

        elif active_incident:

            if success_count >= RECOVERY_THRESHOLD:

                incident_id = active_incident["incident_id"]

                message = (
                    f"Service {service['name']} has recovered."
                )

                connection.execute("""
                    UPDATE service_incidents
                    SET status = 'RECOVERED',
                        last_observed = ?,
                        resolved_at = ?,
                        message = ?
                    WHERE incident_id = ?
                """, (
                    timestamp,
                    timestamp,
                    message,
                    incident_id,
                ))

                record_service_event(
                    connection,
                    incident_id,
                    "RECOVERED",
                    message,
                    timestamp,
                )

                action = "RECOVERED"

            else:
                action = "RECOVERY_PENDING"

    return {
        "service_id": service_id,
        "status": status,
        "action": action,
        "incident_id": incident_id,
        "failure_count": failure_count,
        "success_count": success_count,
    }


def perform_service_check(service_id):
    """Execute a health check and persist its result."""

    service = get_monitored_service(service_id)

    if service is None:
        raise ValueError("Monitored service not found.")

    if not service["enabled"]:
        raise ValueError("Monitored service is disabled.")

    try:
        result = check_service(
            service["url"],
            timeout_seconds=service["timeout_seconds"],
            expected_status_code=service["expected_status_code"],
        )

    except ServiceCheckError as exc:
        result = {
            "checked_at": utc_now(),
            "status": "DOWN",
            "is_available": False,
            "http_status_code": None,
            "response_time_ms": None,
            "error_type": type(exc).__name__,
            "error_message": str(exc),
        }

    return record_service_check(service_id, result)


def get_service_check_history(service_id, limit=50):
    """Return recent health-check history."""

    if (
        isinstance(limit, bool)
        or not isinstance(limit, int)
        or not 1 <= limit <= 500
    ):
        raise ValueError("Limit must be between 1 and 500.")

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM service_check_results
            WHERE service_id = ?
            ORDER BY checked_at DESC
            LIMIT ?
        """, (service_id, limit)).fetchall()

    return [dict(row) for row in rows]


def list_service_incidents(active_only=False):
    """Return service incidents."""

    with get_connection() as connection:
        query = """
            SELECT
                incidents.*,
                services.name AS service_name,
                services.url AS service_url
            FROM service_incidents AS incidents
            JOIN monitored_services AS services
              ON services.service_id = incidents.service_id
        """

        if active_only:
            query += " WHERE incidents.status = 'ACTIVE'"

        query += " ORDER BY incidents.first_observed DESC"

        rows = connection.execute(query).fetchall()

    return [dict(row) for row in rows]


def get_service_incident_timeline(incident_id):
    """Return chronological events for a service incident."""

    with get_connection() as connection:
        incident = connection.execute("""
            SELECT *
            FROM service_incidents
            WHERE incident_id = ?
        """, (incident_id,)).fetchone()

        if incident is None:
            return None

        events = connection.execute("""
            SELECT *
            FROM service_incident_events
            WHERE incident_id = ?
            ORDER BY created_at ASC
        """, (incident_id,)).fetchall()

    return {
        "incident": dict(incident),
        "events": [dict(event) for event in events],
    }