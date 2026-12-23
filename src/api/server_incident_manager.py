import uuid

from src.api.database import get_connection
from src.api.server_manager import refresh_server_statuses
from src.api.notification_manager import create_notification
from datetime import datetime, timezone




NETWORK_SPIKE_CONFIG = {
    "baseline_samples": 20,
    "minimum_samples": 5,
    "warning_multiplier": 3.0,
    "critical_multiplier": 5.0,
    "confirmation_samples": 2,
    "recovery_samples": 3,
    "minimum_baseline_mbps": 0.01,
}

METRIC_THRESHOLDS = {
    "CPU": {
        "field": "cpu_usage",
        "warning": 90,
        "critical": 95,
    },
    "Memory": {
        "field": "memory_usage",
        "warning": 90,
        "critical": 95,
    },
    "Disk": {
        "field": "disk_usage",
        "warning": 90,
        "critical": 95,
    },
}


def record_incident_event(
    connection,
    incident_id,
    event_type,
    message,
    actor=None,
    created_at=None,
):
    """Record a chronological server incident event."""

    timestamp = created_at or datetime.now(timezone.utc).isoformat()

    connection.execute("""
        INSERT INTO server_incident_events (
            event_id,
            incident_id,
            event_type,
            message,
            actor,
            created_at
        )
        VALUES (?, ?, ?, ?, ?, ?)
    """, (
        str(uuid.uuid4()),
        incident_id,
        event_type,
        message,
        actor,
        timestamp,
    ))

    if event_type in ("CREATED", "RECOVERED"):
        incident = connection.execute(
            """
            SELECT server_id, component, severity
            FROM server_incidents
            WHERE incident_id = ?
            """,
            (incident_id,),
        ).fetchone()

        if incident:
            recovered = event_type == "RECOVERED"
            component = incident["component"]

            create_notification(
                connection,
                source_type="SERVER_INCIDENT",
                source_id=incident_id,
                event_type=event_type,
                title=(
                    f"Server incident recovered: {component}"
                    if recovered
                    else f"Server incident: {component}"
                ),
                message=message,
                severity=incident["severity"],
                created_at=timestamp,
            )


def evaluate_metric_incidents(data):
    """
    Evaluate metrics using consecutive unhealthy and healthy readings.
    """

    server_id = data["server_id"]
    timestamp = data["timestamp"]
    results = []

    with get_connection() as connection:

        for component, config in METRIC_THRESHOLDS.items():

            field = config["field"]
            value = float(data[field])

            warning = config["warning"]
            critical = config["critical"]
            recovery = 85

            # Read the latest three measurements for this server.
            recent_rows = connection.execute(f"""
                SELECT {field}
                FROM server_metrics
                WHERE server_id = ?
                  AND {field} IS NOT NULL
                ORDER BY metric_id DESC
                LIMIT 3
            """, (server_id,)).fetchall()

            recent_values = [
                float(row[field]) for row in recent_rows
            ]

            # Require three consecutive unhealthy readings.
            unhealthy_confirmed = (
                len(recent_values) == 3
                and all(v > warning for v in recent_values)
            )

            # Require three consecutive healthy readings.
            healthy_confirmed = (
                len(recent_values) == 3
                and all(v <= recovery for v in recent_values)
            )

            active_incident = connection.execute("""
                SELECT *
                FROM server_incidents
                WHERE server_id = ?
                  AND component = ?
                  AND status = 'ACTIVE'
            """, (server_id, component)).fetchone()

            if active_incident:

                incident_id = active_incident["incident_id"]

                if healthy_confirmed:

                    connection.execute("""
                        UPDATE server_incidents
                        SET status = 'RECOVERED',
                            current_value = ?,
                            last_observed = ?,
                            resolved_at = ?,
                            message = ?
                        WHERE incident_id = ?
                    """, (
                        value,
                        timestamp,
                        timestamp,
                        f"{component} usage recovered to {value:.2f}%.",
                        incident_id,
                    ))

                    record_incident_event(
                        connection,
                        incident_id,
                        "RECOVERED",
                        f"{component} usage recovered to {value:.2f}%.",
                        created_at=timestamp,
                    )

                    results.append({
                        "incident_id": incident_id,
                        "server_id": server_id,
                        "component": component,
                        "action": "RECOVERED",
                        "current_value": value,
                    })

                elif value > warning:

                    severity = (
                        "CRITICAL" if value >= critical else "HIGH"
                    )

                    threshold = (
                        critical if severity == "CRITICAL" else warning
                    )

                    message = (
                        f"{component} usage is {value:.2f}% "
                        f"(threshold: {threshold}%)"
                    )

                    connection.execute("""
                        UPDATE server_incidents
                        SET severity = ?,
                            message = ?,
                            current_value = ?,
                            threshold_value = ?,
                            last_observed = ?,
                            event_count = event_count + 1
                        WHERE incident_id = ?
                    """, (
                        severity,
                        message,
                        value,
                        threshold,
                        timestamp,
                        incident_id,
                    ))

                    record_incident_event(
                        connection,
                        incident_id,
                        "UPDATED",
                        message,
                        created_at=timestamp,
                    )

                    results.append({
                        "incident_id": incident_id,
                        "server_id": server_id,
                        "component": component,
                        "severity": severity,
                        "action": "UPDATED",
                        "current_value": value,
                    })

                else:
                    # Keep the incident active during the recovery period.
                    connection.execute("""
                        UPDATE server_incidents
                        SET current_value = ?,
                            last_observed = ?
                        WHERE incident_id = ?
                    """, (
                        value,
                        timestamp,
                        incident_id,
                    ))

            elif unhealthy_confirmed:

                severity = (
                    "CRITICAL" if value >= critical else "HIGH"
                )

                threshold = (
                    critical if severity == "CRITICAL" else warning
                )

                incident_id = str(uuid.uuid4())

                message = (
                    f"{component} usage is {value:.2f}% "
                    f"(threshold: {threshold}%). "
                    f"Confirmed by 3 consecutive unhealthy readings."
                )

                connection.execute("""
                    INSERT INTO server_incidents (
                        incident_id,
                        server_id,
                        component,
                        severity,
                        status,
                        message,
                        current_value,
                        threshold_value,
                        first_observed,
                        last_observed,
                        event_count
                    )
                    VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?, ?, 3)
                """, (
                    incident_id,
                    server_id,
                    component,
                    severity,
                    message,
                    value,
                    threshold,
                    timestamp,
                    timestamp,
                ))

                record_incident_event(
                    connection,
                    incident_id,
                    "CREATED",
                    message,
                    created_at=timestamp,
                )

                results.append({
                    "incident_id": incident_id,
                    "server_id": server_id,
                    "component": component,
                    "severity": severity,
                    "action": "CREATED",
                    "current_value": value,
                })

        connection.commit()

    return results

def get_server_incidents():
    """Return server incidents with event timelines and durations."""

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT
                i.*,
                s.hostname,
                s.ip_address,
                s.status AS server_status
            FROM server_incidents i
            JOIN servers s ON s.server_id = i.server_id
            ORDER BY
                CASE i.severity
                    WHEN 'CRITICAL' THEN 1
                    WHEN 'HIGH' THEN 2
                    WHEN 'MEDIUM' THEN 3
                    ELSE 4
                END,
                i.first_observed DESC
        """).fetchall()

        incidents = [dict(row) for row in rows]

        events_by_incident = {}

        if incidents:
            incident_ids = [i["incident_id"] for i in incidents]
            placeholders = ",".join("?" for _ in incident_ids)

            event_rows = connection.execute(f"""
                SELECT
                    event_id,
                    incident_id,
                    event_type,
                    message,
                    actor,
                    created_at
                FROM server_incident_events
                WHERE incident_id IN ({placeholders})
                ORDER BY created_at ASC, event_id ASC
            """, incident_ids).fetchall()

            for row in event_rows:
                event = dict(row)
                events_by_incident.setdefault(
                    event["incident_id"], []
                ).append(event)

    now = datetime.now(timezone.utc)

    severity_summary = {
        "CRITICAL": 0,
        "HIGH": 0,
        "MEDIUM": 0,
        "LOW": 0,
    }

    status_summary = {
        "ACTIVE": 0,
        "RECOVERED": 0,
    }

    for incident in incidents:
        severity = incident["severity"]
        status = incident["status"]

        if severity in severity_summary:
            severity_summary[severity] += 1

        if status in status_summary:
            status_summary[status] += 1

        incident["acknowledged"] = bool(
            incident["acknowledged"]
        )

        incident["timeline"] = events_by_incident.get(
            incident["incident_id"], []
        )

        # Calculate how long the incident has remained active.
        start_time = datetime.fromisoformat(
            incident["first_observed"]
        )

        end_time = (
            datetime.fromisoformat(incident["resolved_at"])
            if incident["resolved_at"]
            else now
        )

        if start_time.tzinfo is None:
            start_time = start_time.replace(tzinfo=timezone.utc)

        if end_time.tzinfo is None:
            end_time = end_time.replace(tzinfo=timezone.utc)

        incident["duration_seconds"] = max(
            0,
            int((end_time - start_time).total_seconds())
        )

    return {
        "total_incidents": len(incidents),
        "severity_summary": severity_summary,
        "status_summary": status_summary,
        "incidents": incidents,
    }


def acknowledge_server_incident(incident_id, acknowledged_by):
    """Acknowledge a server incident and record the event."""

    acknowledged_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE server_incidents
            SET acknowledged = 1,
                acknowledged_by = ?,
                acknowledged_at = ?
            WHERE incident_id = ?
        """, (
            acknowledged_by,
            acknowledged_at,
            incident_id,
        ))

        if cursor.rowcount == 0:
            return None

        record_incident_event(
            connection,
            incident_id,
            "ACKNOWLEDGED",
            f"Incident acknowledged by {acknowledged_by}.",
            actor=acknowledged_by,
            created_at=acknowledged_at,
        )

        connection.commit()

    return {
        "incident_id": incident_id,
        "acknowledged": True,
        "acknowledged_by": acknowledged_by,
        "acknowledged_at": acknowledged_at,
    }


def reopen_server_incident(incident_id):
    """Remove acknowledgment and record the reopening event."""

    reopened_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE server_incidents
            SET acknowledged = 0,
                acknowledged_by = NULL,
                acknowledged_at = NULL
            WHERE incident_id = ?
        """, (incident_id,))

        if cursor.rowcount == 0:
            return False

        record_incident_event(
            connection,
            incident_id,
            "REOPENED",
            "Incident acknowledgment was reopened.",
            created_at=reopened_at,
        )

        connection.commit()

    return True

def sync_server_availability_incidents():
    """Create or recover incidents based on server heartbeat status."""

    servers = refresh_server_statuses()
    now = datetime.now(timezone.utc).isoformat()

    results = []

    with get_connection() as connection:

        for server in servers:
            server_id = server["server_id"]
            hostname = server["hostname"]
            server_status = server["status"]

            active_incident = connection.execute("""
                SELECT incident_id
                FROM server_incidents
                WHERE server_id = ?
                  AND component = 'Availability'
                  AND status = 'ACTIVE'
            """, (server_id,)).fetchone()

            if server_status == "OFFLINE" and not active_incident:

                incident_id = str(uuid.uuid4())

                message = (
                    f"Server {hostname} is OFFLINE. "
                    f"Last heartbeat: {server['last_seen']}"
                )

                connection.execute("""
                    INSERT INTO server_incidents (
                        incident_id,
                        server_id,
                        component,
                        severity,
                        status,
                        message,
                        current_value,
                        threshold_value,
                        first_observed,
                        last_observed,
                        event_count
                    )
                    VALUES (?, ?, 'Availability', 'CRITICAL',
                            'ACTIVE', ?, NULL, NULL, ?, ?, 1)
                """, (
                    incident_id,
                    server_id,
                    message,
                    now,
                    now,
                ))

                record_incident_event(
                    connection,
                    incident_id,
                    "CREATED",
                    message,
                    created_at=now,
                )

                results.append({
                    "incident_id": incident_id,
                    "server_id": server_id,
                    "component": "Availability",
                    "action": "CREATED",
                })

            elif server_status == "ONLINE" and active_incident:

                connection.execute("""
                    UPDATE server_incidents
                    SET status = 'RECOVERED',
                        message = 'Server heartbeat restored.',
                        last_observed = ?,
                        resolved_at = ?
                    WHERE incident_id = ?
                """, (
                    now,
                    now,
                    active_incident["incident_id"],
                ))

                record_incident_event(
                    connection,
                    active_incident["incident_id"],
                    "RECOVERED",
                    "Server heartbeat restored.",
                    created_at=now,
                )
                
                results.append({
                    "incident_id": active_incident["incident_id"],
                    "server_id": server_id,
                    "component": "Availability",
                    "action": "RECOVERED",
                })

        connection.commit()

    return results

def evaluate_network_spikes(server_id, timestamp):
    """Detect sustained per-interface traffic spikes against historical baselines."""

    config = NETWORK_SPIKE_CONFIG
    results = []

    with get_connection() as connection:
        interfaces = connection.execute("""
            SELECT DISTINCT interface_name
            FROM server_network_traffic
            WHERE server_id = ?
              AND interface_name != 'lo'
        """, (server_id,)).fetchall()

        for interface in interfaces:
            interface_name = interface["interface_name"]

            for direction, field in (
                ("DOWNLOAD", "download_mbps"),
                ("UPLOAD", "upload_mbps"),
            ):
                component = f"Network {direction} - {interface_name}"

                # Exclude recent confirmation samples from the baseline.
                baseline_rows = connection.execute(f"""
                    SELECT {field}
                    FROM server_network_traffic
                    WHERE server_id = ?
                      AND interface_name = ?
                      AND timestamp < ?
                    ORDER BY traffic_id DESC
                    LIMIT ? OFFSET ?
                """, (
                    server_id,
                    interface_name,
                    timestamp,
                    config["baseline_samples"],
                    config["confirmation_samples"],
                )).fetchall()

                baseline_values = [
                    max(0.0, float(row[field] or 0))
                    for row in baseline_rows
                ]

                if len(baseline_values) < config["minimum_samples"]:
                    continue

                baseline = sum(baseline_values) / len(baseline_values)

                threshold_base = max(
                    baseline,
                    config["minimum_baseline_mbps"],
                )

                warning = threshold_base * config["warning_multiplier"]
                critical = threshold_base * config["critical_multiplier"]

                recent_rows = connection.execute(f"""
                    SELECT {field}
                    FROM server_network_traffic
                    WHERE server_id = ?
                      AND interface_name = ?
                      AND timestamp <= ?
                    ORDER BY traffic_id DESC
                    LIMIT ?
                """, (
                    server_id,
                    interface_name,
                    timestamp,
                    max(
                        config["confirmation_samples"],
                        config["recovery_samples"],
                    ),
                )).fetchall()

                recent_values = [
                    max(0.0, float(row[field] or 0))
                    for row in recent_rows
                ]

                active = connection.execute("""
                    SELECT *
                    FROM server_incidents
                    WHERE server_id = ?
                      AND component = ?
                      AND status = 'ACTIVE'
                """, (server_id, component)).fetchone()

                if active:
                    incident_id = active["incident_id"]

                    healthy = (
                        len(recent_values) >= config["recovery_samples"]
                        and all(
                            value < warning
                            for value in recent_values[:config["recovery_samples"]]
                        )
                    )

                    if healthy:
                        connection.execute("""
                            UPDATE server_incidents
                            SET status = 'RECOVERED',
                                resolved_at = ?,
                                last_observed = ?,
                                current_value = ?,
                                message = ?
                            WHERE incident_id = ?
                        """, (
                            timestamp,
                            timestamp,
                            recent_values[0],
                            f"{component} traffic returned to normal.",
                            incident_id,
                        ))

                        record_incident_event(
                            connection,
                            incident_id,
                            "RECOVERED",
                            f"{component} traffic returned to normal.",
                            created_at=timestamp,
                        )

                        results.append({
                            "incident_id": incident_id,
                            "component": component,
                            "action": "RECOVERED",
                        })

                    elif recent_values and recent_values[0] >= warning:
                        value = recent_values[0]
                        severity = (
                            "CRITICAL" if value >= critical else "HIGH"
                        )

                        message = (
                            f"{component} traffic is {value:.4f} Mbps; "
                            f"baseline {baseline:.4f} Mbps."
                        )

                        connection.execute("""
                            UPDATE server_incidents
                            SET severity = ?,
                                message = ?,
                                current_value = ?,
                                threshold_value = ?,
                                last_observed = ?,
                                event_count = event_count + 1
                            WHERE incident_id = ?
                        """, (
                            severity,
                            message,
                            value,
                            critical if severity == "CRITICAL" else warning,
                            timestamp,
                            incident_id,
                        ))

                        record_incident_event(
                            connection,
                            incident_id,
                            "UPDATED",
                            message,
                            created_at=timestamp,
                        )

                else:
                    confirmed = (
                        len(recent_values) >= config["confirmation_samples"]
                        and all(
                            value >= warning
                            for value in recent_values[:config["confirmation_samples"]]
                        )
                    )

                    if not confirmed:
                        continue

                    value = recent_values[0]
                    severity = (
                        "CRITICAL" if value >= critical else "HIGH"
                    )
                    threshold = (
                        critical if severity == "CRITICAL" else warning
                    )

                    incident_id = str(uuid.uuid4())

                    message = (
                        f"{component} traffic spike detected: "
                        f"{value:.4f} Mbps versus baseline "
                        f"{baseline:.4f} Mbps. "
                        f"Threshold: {threshold:.4f} Mbps."
                    )

                    connection.execute("""
                        INSERT INTO server_incidents (
                            incident_id,
                            server_id,
                            component,
                            severity,
                            status,
                            message,
                            current_value,
                            threshold_value,
                            first_observed,
                            last_observed,
                            event_count
                        )
                        VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?, ?, ?)
                    """, (
                        incident_id,
                        server_id,
                        component,
                        severity,
                        message,
                        value,
                        threshold,
                        timestamp,
                        timestamp,
                        config["confirmation_samples"],
                    ))

                    record_incident_event(
                        connection,
                        incident_id,
                        "CREATED",
                        message,
                        created_at=timestamp,
                    )

                    results.append({
                        "incident_id": incident_id,
                        "component": component,
                        "severity": severity,
                        "action": "CREATED",
                    })

        connection.commit()

    return results


def evaluate_network_health(server_id, checked_at):
    """
    Detect gateway, packet-loss, latency and DNS incidents.

    Requires two consecutive unhealthy diagnostic samples to create
    an incident and three consecutive healthy samples to recover it.
    """

    components = (
        "Network Gateway",
        "Network Packet Loss",
        "Network Latency",
        "Network DNS",
    )

    results = []

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT diagnostic.*
            FROM server_network_diagnostics AS diagnostic
            JOIN (
                SELECT MAX(diagnostic_id) AS diagnostic_id
                FROM server_network_diagnostics
                WHERE server_id = ?
                  AND checked_at <= ?
                GROUP BY checked_at
                ORDER BY MAX(diagnostic_id) DESC
                LIMIT 3
            ) AS latest
            ON diagnostic.diagnostic_id = latest.diagnostic_id
            ORDER BY diagnostic.diagnostic_id DESC
        """, (server_id, checked_at)).fetchall()

        if not rows:
            return results

        records = [dict(row) for row in rows]

        def evaluate(record, component):
            if component == "Network Gateway":
                status = record["gateway_status"]

                if status == "UNREACHABLE":
                    return ("UNHEALTHY", "CRITICAL", 1.0, 1.0,
                            "Default gateway is unreachable.")

                if status == "HEALTHY":
                    return ("HEALTHY", None, 0.0, 1.0, None)

            elif component == "Network Packet Loss":
                value = record["gateway_packet_loss_percent"]

                if value is None:
                    return None

                value = float(value)

                if value >= 50:
                    return ("UNHEALTHY", "CRITICAL", value, 50.0,
                            f"Gateway packet loss is {value:.1f}%.")

                if value >= 20:
                    return ("UNHEALTHY", "HIGH", value, 20.0,
                            f"Gateway packet loss is {value:.1f}%.")

                return ("HEALTHY", None, value, 20.0, None)

            elif component == "Network Latency":
                value = record["gateway_latency_ms"]

                if value is None:
                    return None

                value = float(value)

                if value >= 250:
                    return ("UNHEALTHY", "HIGH", value, 250.0,
                            f"Gateway latency is {value:.2f} ms.")

                if value >= 100:
                    return ("UNHEALTHY", "MEDIUM", value, 100.0,
                            f"Gateway latency is {value:.2f} ms.")

                return ("HEALTHY", None, value, 100.0, None)

            elif component == "Network DNS":
                status = record["dns_status"]

                if status == "FAILED":
                    return ("UNHEALTHY", "HIGH", 1.0, 1.0,
                            "DNS resolution failed.")

                if status == "HEALTHY":
                    return ("HEALTHY", None, 0.0, 1.0, None)

            return None

        for component in components:
            observations = [
                evaluate(record, component)
                for record in records
            ]

            active = connection.execute("""
                SELECT *
                FROM server_incidents
                WHERE server_id = ?
                  AND component = ?
                  AND status = 'ACTIVE'
            """, (server_id, component)).fetchone()

            latest = observations[0]

            if latest is None:
                continue

            if active:
                healthy = (
                    len(observations) >= 3
                    and all(
                        observation is not None
                        and observation[0] == "HEALTHY"
                        for observation in observations[:3]
                    )
                )

                if healthy:
                    incident_id = active["incident_id"]
                    message = f"{component} has recovered."

                    connection.execute("""
                        UPDATE server_incidents
                        SET status = 'RECOVERED',
                            current_value = ?,
                            last_observed = ?,
                            resolved_at = ?,
                            message = ?
                        WHERE incident_id = ?
                    """, (
                        latest[2],
                        checked_at,
                        checked_at,
                        message,
                        incident_id,
                    ))

                    record_incident_event(
                        connection,
                        incident_id,
                        "RECOVERED",
                        message,
                        created_at=checked_at,
                    )

                    results.append({
                        "incident_id": incident_id,
                        "component": component,
                        "action": "RECOVERED",
                    })

                elif latest[0] == "UNHEALTHY":
                    severity = latest[1]
                    value = latest[2]
                    threshold = latest[3]
                    message = latest[4]

                    connection.execute("""
                        UPDATE server_incidents
                        SET severity = ?,
                            current_value = ?,
                            threshold_value = ?,
                            last_observed = ?,
                            message = ?,
                            event_count = event_count + 1
                        WHERE incident_id = ?
                    """, (
                        severity,
                        value,
                        threshold,
                        checked_at,
                        message,
                        active["incident_id"],
                    ))

                    record_incident_event(
                        connection,
                        active["incident_id"],
                        "UPDATED",
                        message,
                        created_at=checked_at,
                    )

                    results.append({
                        "incident_id": active["incident_id"],
                        "component": component,
                        "severity": severity,
                        "action": "UPDATED",
                    })

            else:
                confirmed = (
                    len(observations) >= 2
                    and all(
                        observation is not None
                        and observation[0] == "UNHEALTHY"
                        for observation in observations[:2]
                    )
                )

                if not confirmed:
                    continue

                severity = latest[1]
                value = latest[2]
                threshold = latest[3]
                message = latest[4]
                incident_id = str(uuid.uuid4())

                connection.execute("""
                    INSERT INTO server_incidents (
                        incident_id,
                        server_id,
                        component,
                        severity,
                        status,
                        message,
                        current_value,
                        threshold_value,
                        first_observed,
                        last_observed,
                        event_count
                    )
                    VALUES (?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?, ?, 2)
                """, (
                    incident_id,
                    server_id,
                    component,
                    severity,
                    message,
                    value,
                    threshold,
                    records[1]["checked_at"],
                    checked_at,
                ))

                record_incident_event(
                    connection,
                    incident_id,
                    "CREATED",
                    message,
                    created_at=checked_at,
                )

                results.append({
                    "incident_id": incident_id,
                    "component": component,
                    "severity": severity,
                    "action": "CREATED",
                })

        connection.commit()

    return results
