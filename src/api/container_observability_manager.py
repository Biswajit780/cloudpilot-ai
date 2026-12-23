"""Persistent container telemetry, incidents, forecasting and correlation."""

import json
import math
import uuid
from datetime import datetime, timezone, timedelta

from src.api.database import get_connection
from src.api.notification_manager import create_notification


def _now():
    return datetime.now(timezone.utc).isoformat()


def _number(value):
    if value is None:
        return None
    try:
        result = float(str(value).strip().removesuffix("%"))
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def _integer(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _json(row):
    return dict(row) if row else None


def _record_event(connection, incident, event_type, message, timestamp):
    connection.execute("""
        INSERT INTO container_incident_events
        (event_id, incident_id, event_type, message, created_at)
        VALUES (?, ?, ?, ?, ?)
    """, (str(uuid.uuid4()), incident["incident_id"],
          event_type, message, timestamp))

    if event_type in ("CREATED", "RECOVERED"):
        create_notification(
            connection=connection,
            source_type="CONTAINER_INCIDENT",
            source_id=incident["incident_id"],
            event_type=event_type,
            title=f"Container incident: {incident['component']}",
            message=f"{incident['container_name']}: {message}",
            severity=incident["severity"],
            created_at=timestamp,
        )


def _evaluate_incident(connection, server_id, container, component,
                        condition, message, value, threshold, timestamp):
    container_id = container["container_id"]
    active = connection.execute("""
        SELECT * FROM container_incidents
        WHERE server_id = ? AND container_id = ?
          AND component = ? AND status = 'ACTIVE'
        LIMIT 1
    """, (server_id, container_id, component)).fetchone()

    if condition:
        severity = (
            "CRITICAL" if component in ("Container State", "Container Health")
            or (value is not None and threshold is not None
                and value >= 95)
            else "HIGH"
        )

        if active:
            connection.execute("""
                UPDATE container_incidents
                SET last_observed = ?, current_value = ?,
                    message = ?, recovery_count = 0
                WHERE incident_id = ?
            """, (timestamp, value, message, active["incident_id"]))
        else:
            incident_id = str(uuid.uuid4())
            connection.execute("""
                INSERT INTO container_incidents (
                    incident_id, server_id, container_id, container_name,
                    component, severity, status, message, current_value,
                    threshold_value, first_observed, last_observed,
                    event_count, recovery_count
                ) VALUES (?, ?, ?, ?, ?, ?, 'ACTIVE', ?, ?, ?, ?, ?, 1, 0)
            """, (
                incident_id, server_id, container_id,
                container["container_name"], component, severity,
                message, value, threshold, timestamp, timestamp,
            ))
            active = connection.execute("""
                SELECT * FROM container_incidents WHERE incident_id = ?
            """, (incident_id,)).fetchone()
            _record_event(connection, active, "CREATED", message, timestamp)

    elif active:
        recovery_count = int(active["recovery_count"] or 0) + 1
        if recovery_count >= 3:
            connection.execute("""
                UPDATE container_incidents
                SET status = 'RECOVERED', resolved_at = ?,
                    last_observed = ?, recovery_count = ?
                WHERE incident_id = ?
            """, (timestamp, timestamp, recovery_count,
                  active["incident_id"]))
            _record_event(
                connection, active, "RECOVERED",
                f"{component} returned to a healthy state.", timestamp,
            )
        else:
            connection.execute("""
                UPDATE container_incidents
                SET recovery_count = ?, last_observed = ?
                WHERE incident_id = ?
            """, (recovery_count, timestamp, active["incident_id"]))


def ingest_container_snapshot(server_id, snapshot):
    """Persist one fresh agent snapshot and evaluate container incidents."""
    if not isinstance(snapshot, dict) or snapshot.get("available") is not True:
        return {"saved": False, "reason": "snapshot_unavailable"}

    try:
        timestamp = datetime.fromisoformat(
            snapshot["collected_at"].replace("Z", "+00:00")
        ).astimezone(timezone.utc).isoformat()
    except (KeyError, TypeError, ValueError):
        return {"saved": False, "reason": "invalid_timestamp"}

    age = (datetime.now(timezone.utc) -
           datetime.fromisoformat(timestamp)).total_seconds()
    if age < -60 or age > 90:
        return {"saved": False, "reason": "stale_snapshot"}

    saved = 0
    with get_connection() as connection:
        server = connection.execute(
            "SELECT server_id FROM servers WHERE server_id = ?",
            (server_id,),
        ).fetchone()
        if not server:
            return {"saved": False, "reason": "unknown_server"}

        for item in snapshot.get("containers", []):
            if not isinstance(item, dict):
                continue
            container_id = (
                item.get("full_id") or item.get("id") or item.get("name")
            )
            if not container_id:
                continue

            name = item.get("name") or container_id
            cpu = _number(item.get("cpu_percent"))
            memory = _number(item.get("memory_percent"))
            restart_count = _integer(item.get("restart_count"))
            rx = _integer(item.get("network_rx_bytes"))
            tx = _integer(item.get("network_tx_bytes"))
            memory_bytes = _integer(item.get("memory_usage_bytes"))
            memory_limit = _integer(item.get("memory_limit_bytes"))
            pids = _integer(item.get("pids"))
            state = str(item.get("state") or "unknown").lower()
            health = str(item.get("health") or "unknown").lower()

            previous = connection.execute("""
                SELECT * FROM container_metrics_history
                WHERE server_id = ? AND container_id = ?
                ORDER BY timestamp DESC LIMIT 1
            """, (server_id, container_id)).fetchone()

            rx_rate = tx_rate = None
            if previous:
                try:
                    elapsed = (
                        datetime.fromisoformat(timestamp) -
                        datetime.fromisoformat(previous["timestamp"])
                    ).total_seconds()
                    if elapsed > 0:
                        old_rx = previous["network_rx_bytes"]
                        old_tx = previous["network_tx_bytes"]
                        if rx is not None and old_rx is not None and rx >= old_rx:
                            rx_rate = round((rx - old_rx) / elapsed, 2)
                        if tx is not None and old_tx is not None and tx >= old_tx:
                            tx_rate = round((tx - old_tx) / elapsed, 2)
                except (TypeError, ValueError):
                    pass

            previous_restarts = (
                previous["restart_count"] if previous else None
            )
            restart_increased = (
                restart_count is not None
                and previous_restarts is not None
                and restart_count > previous_restarts
            )

            connection.execute("""
                INSERT INTO container_metrics_history (
                    server_id, container_id, container_name, image,
                    timestamp, state, health, status, cpu_percent,
                    memory_percent, memory_usage_bytes, memory_limit_bytes,
                    network_rx_bytes, network_tx_bytes,
                    network_rx_bytes_per_sec, network_tx_bytes_per_sec,
                    restart_count, pids
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                server_id, container_id, name, item.get("image"),
                timestamp, state, health, item.get("status"), cpu, memory,
                memory_bytes, memory_limit, rx, tx, rx_rate, tx_rate,
                restart_count, pids,
            ))
            saved += 1

            container = {
                "container_id": container_id,
                "container_name": name,
            }

            _evaluate_incident(
                connection, server_id, container, "Container CPU",
                cpu is not None and cpu >= 90,
                f"Container CPU usage is {cpu:.2f}%." if cpu is not None else "",
                cpu, 90, timestamp,
            )
            _evaluate_incident(
                connection, server_id, container, "Container Memory",
                memory is not None and memory >= 90,
                f"Container memory usage is {memory:.2f}%."
                if memory is not None else "",
                memory, 90, timestamp,
            )
            _evaluate_incident(
                connection, server_id, container, "Container State",
                state not in ("running", "unknown"),
                f"Container state is {state}.",
                None, None, timestamp,
            )
            _evaluate_incident(
                connection, server_id, container, "Container Health",
                health == "unhealthy",
                "Docker reports the container as unhealthy.",
                None, None, timestamp,
            )
            _evaluate_incident(
                connection, server_id, container, "Container Restarts",
                restart_increased,
                f"Container restart count increased to {restart_count}.",
                restart_count, previous_restarts, timestamp,
            )

        # Retain a bounded 30-day metric history.
        cutoff = (
            datetime.now(timezone.utc) - timedelta(days=30)
        ).isoformat()
        connection.execute("""
            DELETE FROM container_metrics_history WHERE timestamp < ?
        """, (cutoff,))

    return {"saved": True, "containers_saved": saved, "server_id": server_id}


def get_container_detail(container_id, server_id=None):
    with get_connection() as connection:
        query = """
            SELECT * FROM container_metrics_history
            WHERE container_id = ?
        """
        params = [container_id]
        if server_id:
            query += " AND server_id = ?"
            params.append(server_id)
        query += " ORDER BY timestamp DESC LIMIT 1"
        latest = connection.execute(query, params).fetchone()
        if not latest:
            return None

        result = dict(latest)
        result["network_rx_mbps"] = (
            round(result["network_rx_bytes_per_sec"] * 8 / 1_000_000, 4)
            if result["network_rx_bytes_per_sec"] is not None else None
        )
        result["network_tx_mbps"] = (
            round(result["network_tx_bytes_per_sec"] * 8 / 1_000_000, 4)
            if result["network_tx_bytes_per_sec"] is not None else None
        )
        return result


def get_container_history(container_id, server_id=None, hours=24):
    hours = max(1, min(int(hours), 720))
    cutoff = (datetime.now(timezone.utc) -
              timedelta(hours=hours)).isoformat()
    with get_connection() as connection:
        query = """
            SELECT * FROM container_metrics_history
            WHERE container_id = ? AND timestamp >= ?
        """
        params = [container_id, cutoff]
        if server_id:
            query += " AND server_id = ?"
            params.append(server_id)
        query += " ORDER BY timestamp ASC"
        rows = connection.execute(query, params).fetchall()
    return {"count": len(rows), "hours": hours,
            "metrics": [dict(row) for row in rows]}


def get_container_incidents(status=None, server_id=None):
    with get_connection() as connection:
        query = "SELECT * FROM container_incidents WHERE 1=1"
        params = []
        if status:
            query += " AND status = ?"
            params.append(status.upper())
        if server_id:
            query += " AND server_id = ?"
            params.append(server_id)
        query += " ORDER BY last_observed DESC LIMIT 500"
        incidents = connection.execute(query, params).fetchall()

        result = []
        for incident in incidents:
            item = dict(incident)
            events = connection.execute("""
                SELECT event_type, message, created_at
                FROM container_incident_events
                WHERE incident_id = ? ORDER BY created_at ASC
            """, (item["incident_id"],)).fetchall()
            item["events"] = [dict(event) for event in events]
            result.append(item)
    return {"count": len(result), "incidents": result}



def acknowledge_container_incident(incident_id, acknowledged_by):
    """Acknowledge an active container incident and record its timeline event."""
    actor = str(acknowledged_by or "").strip()
    if not actor:
        return None

    timestamp = _now()
    with get_connection() as connection:
        incident = connection.execute("""
            SELECT * FROM container_incidents
            WHERE incident_id = ? AND status = 'ACTIVE'
        """, (incident_id,)).fetchone()

        if not incident:
            return None

        connection.execute("""
            UPDATE container_incidents
            SET acknowledged = 1,
                acknowledged_by = ?,
                acknowledged_at = ?
            WHERE incident_id = ?
        """, (actor, timestamp, incident_id))

        _record_event(
            connection, incident, "ACKNOWLEDGED",
            f"Incident acknowledged by {actor}.", timestamp,
        )

    return {
        "incident_id": incident_id,
        "acknowledged": True,
        "acknowledged_by": actor,
        "acknowledged_at": timestamp,
    }


def reopen_container_incident(incident_id):
    """Remove acknowledgement from an active container incident."""
    timestamp = _now()
    with get_connection() as connection:
        incident = connection.execute("""
            SELECT * FROM container_incidents
            WHERE incident_id = ?
              AND status = 'ACTIVE'
              AND acknowledged = 1
        """, (incident_id,)).fetchone()

        if not incident:
            return False

        connection.execute("""
            UPDATE container_incidents
            SET acknowledged = 0,
                acknowledged_by = NULL,
                acknowledged_at = NULL
            WHERE incident_id = ?
        """, (incident_id,))

        _record_event(
            connection, incident, "REOPENED",
            "Incident acknowledgment was reopened.", timestamp,
        )

    return True


def get_container_forecasts(server_id=None, hours=24):
    """Forecast logical containers across Docker instance recreations."""
    hours = max(1, min(int(hours), 168))
    cutoff = (
        datetime.now(timezone.utc) - timedelta(hours=hours)
    ).isoformat()

    with get_connection() as connection:
        query = """
            SELECT * FROM container_metrics_history
            WHERE timestamp >= ?
        """
        params = [cutoff]
        if server_id:
            query += " AND server_id = ?"
            params.append(server_id)
        query += " ORDER BY server_id, container_name, timestamp"
        rows = connection.execute(query, params).fetchall()

    groups = {}
    for row in rows:
        sample = dict(row)
        key = (sample["server_id"], sample["container_name"])
        groups.setdefault(key, []).append(sample)

    forecasts = []

    for (sid, name), samples in groups.items():
        samples.sort(key=lambda item: item["timestamp"])
        latest = samples[-1]
        instance_ids = sorted({
            sample["container_id"] for sample in samples
        })

        valid_samples = []
        for sample in samples:
            try:
                parsed = datetime.fromisoformat(
                    sample["timestamp"].replace("Z", "+00:00")
                )
                if parsed.tzinfo is None:
                    parsed = parsed.replace(tzinfo=timezone.utc)
                valid_samples.append((parsed.timestamp(), sample))
            except (TypeError, ValueError):
                continue

        def estimate(field):
            points = []
            for sample_time, sample in valid_samples:
                value = _number(sample.get(field))
                if value is not None:
                    points.append((sample_time, value))

            if len(points) < 5:
                return None

            origin = points[0][0]
            xs = [point[0] - origin for point in points]
            ys = [point[1] for point in points]
            xmean = sum(xs) / len(xs)
            ymean = sum(ys) / len(ys)
            denominator = sum((x - xmean) ** 2 for x in xs)

            if denominator <= 0:
                return None

            slope = sum(
                (x - xmean) * (y - ymean)
                for x, y in zip(xs, ys)
            ) / denominator

            if slope <= 0:
                return None

            remaining = 90 - ys[-1]
            return round(max(0, remaining / slope / 3600), 2)

        cpu_hours = estimate("cpu_percent")
        memory_hours = estimate("memory_percent")

        enough_data = len(valid_samples) >= 5

        forecasts.append({
            "server_id": sid,
            "container_id": latest["container_id"],
            "container_name": name,
            "sample_count": len(samples),
            "valid_sample_count": len(valid_samples),
            "instance_count": len(instance_ids),
            "instance_ids": instance_ids,
            "forecast_status": (
                "INSUFFICIENT_DATA" if not enough_data
                else "TREND_DETECTED"
                if cpu_hours is not None or memory_hours is not None
                else "NO_INCREASING_TREND"
            ),
            "cpu_hours_to_90": cpu_hours,
            "memory_hours_to_90": memory_hours,
        })

    forecasts.sort(
        key=lambda item: (
            item["server_id"],
            item["container_name"].lower(),
        )
    )
    return {"count": len(forecasts), "forecasts": forecasts}


def get_container_correlations(window_minutes=15):
    window_minutes = max(1, min(int(window_minutes), 1440))
    with get_connection() as connection:
        containers = connection.execute("""
            SELECT * FROM container_incidents
            WHERE status = 'ACTIVE'
        """).fetchall()
        servers = connection.execute("""
            SELECT * FROM server_incidents
            WHERE status = 'ACTIVE'
        """).fetchall()

    pairs = []
    for container in containers:
        try:
            container_time = datetime.fromisoformat(
                container["last_observed"]
            )
        except (TypeError, ValueError):
            continue
        for server in servers:
            if server["server_id"] != container["server_id"]:
                continue
            try:
                server_time = datetime.fromisoformat(server["last_observed"])
            except (TypeError, ValueError):
                continue
            difference = abs(
                (container_time - server_time).total_seconds()
            ) / 60
            if difference <= window_minutes:
                pairs.append({
                    "container_incident_id": container["incident_id"],
                    "container_name": container["container_name"],
                    "container_component": container["component"],
                    "container_message": container["message"],
                    "server_incident_id": server["incident_id"],
                    "server_component": server["component"],
                    "server_message": server["message"],
                    "server_id": server["server_id"],
                    "time_difference_minutes": round(difference, 2),
                    "relationship": "TEMPORAL_CORRELATION",
                    "explanation": (
                        "These incidents occurred on the same server "
                        "within the selected time window. This indicates "
                        "temporal correlation, not proven causation."
                    ),
                })
    return {"window_minutes": window_minutes,
            "count": len(pairs), "correlations": pairs}



def get_latest_container_snapshots():
    """Return the latest fresh sample for each server/container."""
    now = datetime.now(timezone.utc)
    oldest = now - timedelta(seconds=90)
    newest = now + timedelta(seconds=60)

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT h.*
            FROM container_metrics_history h
            INNER JOIN (
                SELECT server_id, container_id, MAX(timestamp) AS latest
                FROM container_metrics_history
                GROUP BY server_id, container_id
            ) latest
            ON latest.server_id = h.server_id
            AND latest.container_id = h.container_id
            AND latest.latest = h.timestamp
            ORDER BY h.server_id, h.container_name
        """).fetchall()

    fresh = []
    stale_count = 0

    for row in rows:
        item = dict(row)
        try:
            observed = datetime.fromisoformat(
                item["timestamp"].replace("Z", "+00:00")
            )
            if observed.tzinfo is None:
                observed = observed.replace(tzinfo=timezone.utc)
            observed = observed.astimezone(timezone.utc)
        except (TypeError, ValueError):
            stale_count += 1
            continue

        if observed < oldest or observed > newest:
            stale_count += 1
            continue

        fresh.append(item)

    unhealthy = any(
        item.get("state") not in ("running", "unknown")
        or item.get("health") == "unhealthy"
        for item in fresh
    )

    return {
        "available": bool(fresh),
        "status": (
            "WARNING" if unhealthy
            else "HEALTHY" if fresh
            else "UNKNOWN"
        ),
        "container_count": len(fresh),
        "stale_container_count": stale_count,
        "containers": fresh,
        "collected_at": max(
            (item["timestamp"] for item in fresh), default=None
        ),
    }
