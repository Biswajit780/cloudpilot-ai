import json
from datetime import datetime, timezone, timedelta

from src.api.database import get_connection


OFFLINE_THRESHOLD_SECONDS = 60


def receive_heartbeat(data):
    """Register a server and save its latest metrics."""

    timestamp = data["timestamp"]

    with get_connection() as connection:

        connection.execute("""
            INSERT INTO servers (
                server_id,
                hostname,
                ip_address,
                platform,
                agent_version,
                registered_at,
                last_seen,
                status
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 'ONLINE')

            ON CONFLICT(server_id)
            DO UPDATE SET
                hostname = excluded.hostname,
                ip_address = excluded.ip_address,
                platform = excluded.platform,
                agent_version = excluded.agent_version,
                last_seen = excluded.last_seen,
                status = 'ONLINE'
        """, (
            data["server_id"],
            data["hostname"],
            data["ip_address"],
            data["platform"],
            data["agent_version"],
            timestamp,
            timestamp
        ))

        connection.execute("""
            INSERT INTO server_metrics (
                server_id,
                timestamp,
                cpu_usage,
                memory_usage,
                available_memory_mb,
                disk_usage,
                network_sent_bytes,
                network_recv_bytes
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            data["server_id"],
            timestamp,
            data["cpu_usage"],
            data["memory_usage"],
            data["available_memory_mb"],
            data["disk_usage"],
            data["network_sent_bytes"],
            data["network_recv_bytes"]
        ))

        connection.commit()

    return {
        "message": "Heartbeat received successfully",
        "server_id": data["server_id"],
        "hostname": data["hostname"],
        "status": "ONLINE",
        "timestamp": timestamp
    }


def get_servers():
    """Return all registered servers with their latest metrics."""

    offline_before = (
        datetime.now(timezone.utc)
        - timedelta(seconds=OFFLINE_THRESHOLD_SECONDS)
    ).isoformat()

    with get_connection() as connection:

        # Update server status based on the latest heartbeat
        connection.execute("""
            UPDATE servers
            SET status = 'OFFLINE'
            WHERE last_seen < ?
        """, (offline_before,))

        # Retrieve registered servers and metric counts
        rows = connection.execute("""
            SELECT
                s.*,
                (
                    SELECT COUNT(*)
                    FROM server_metrics m
                    WHERE m.server_id = s.server_id
                ) AS metric_count
            FROM servers s
            ORDER BY s.hostname
        """).fetchall()

        # Retrieve the latest metric record for every server
        latest_rows = connection.execute("""
            SELECT m.*
            FROM server_metrics m
            INNER JOIN (
                SELECT
                    server_id,
                    MAX(metric_id) AS latest_metric_id
                FROM server_metrics
                GROUP BY server_id
            ) latest
            ON m.metric_id = latest.latest_metric_id
        """).fetchall()

    # Map latest metrics to their corresponding servers
    latest_metrics = {
        row["server_id"]: dict(row)
        for row in latest_rows
    }

    servers = []

    for row in rows:
        server = dict(row)

        server["latest_metrics"] = latest_metrics.get(
            server["server_id"]
        )

        servers.append(server)

    return servers



def update_server_metadata(server_id, environment, server_group):
    """Update environment and group metadata for a registered server."""

    with get_connection() as connection:
        cursor = connection.execute("""
            UPDATE servers
            SET environment = ?,
                server_group = ?
            WHERE server_id = ?
        """, (environment, server_group, server_id))

        connection.commit()

        if cursor.rowcount == 0:
            return None

        row = connection.execute("""
            SELECT server_id, hostname, environment, server_group
            FROM servers
            WHERE server_id = ?
        """, (server_id,)).fetchone()

    return dict(row)


def get_server_metrics(server_id, limit=50):
    """Return recent metric history for one server."""

    limit = max(1, min(limit, 500))

    with get_connection() as connection:

        server = connection.execute("""
            SELECT server_id, hostname
            FROM servers
            WHERE server_id = ?
        """, (server_id,)).fetchone()

        if server is None:
            return None

        rows = connection.execute("""
            SELECT *
            FROM server_metrics
            WHERE server_id = ?
            ORDER BY timestamp DESC
            LIMIT ?
        """, (server_id, limit)).fetchall()

    return {
        "server": dict(server),
        "count": len(rows),
        "metrics": [dict(row) for row in rows]
    }

def refresh_server_statuses():
    """Update server availability using the last heartbeat timestamp."""

    offline_before = (
        datetime.now(timezone.utc)
        - timedelta(seconds=OFFLINE_THRESHOLD_SECONDS)
    ).isoformat()

    with get_connection() as connection:
        connection.execute("""
            UPDATE servers
            SET status = 'OFFLINE'
            WHERE last_seen < ?
              AND status != 'OFFLINE'
        """, (offline_before,))

        rows = connection.execute("""
            SELECT server_id, hostname, last_seen, status
            FROM servers
        """).fetchall()

        connection.commit()

    return [dict(row) for row in rows]

def save_server_infrastructure(server_id, inventory):
    """Save or update the latest infrastructure inventory for a server."""

    with get_connection() as connection:
        server = connection.execute("""
            SELECT server_id
            FROM servers
            WHERE server_id = ?
        """, (server_id,)).fetchone()

        if server is None:
            return None

        connection.execute("""
            INSERT INTO server_infrastructure (
                server_id,
                os_name,
                os_version,
                os_id,
                kernel_version,
                architecture,
                cpu_model,
                cpu_physical_cores,
                cpu_logical_cores,
                total_memory_mb,
                total_memory_gb,
                uptime_seconds,
                discovered_at,
                disks_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

            ON CONFLICT(server_id)
            DO UPDATE SET
                os_name = excluded.os_name,
                os_version = excluded.os_version,
                os_id = excluded.os_id,
                kernel_version = excluded.kernel_version,
                architecture = excluded.architecture,
                cpu_model = excluded.cpu_model,
                cpu_physical_cores = excluded.cpu_physical_cores,
                cpu_logical_cores = excluded.cpu_logical_cores,
                total_memory_mb = excluded.total_memory_mb,
                total_memory_gb = excluded.total_memory_gb,
                uptime_seconds = excluded.uptime_seconds,
                discovered_at = excluded.discovered_at,
                disks_json = excluded.disks_json
        """, (
            server_id,
            inventory.get("os_name"),
            inventory.get("os_version"),
            inventory.get("os_id"),
            inventory.get("kernel_version"),
            inventory.get("architecture"),
            inventory.get("cpu_model"),
            inventory.get("cpu_physical_cores"),
            inventory.get("cpu_logical_cores"),
            inventory.get("total_memory_mb"),
            inventory.get("total_memory_gb"),
            inventory.get("uptime_seconds"),
            inventory.get("discovered_at"),
            json.dumps(inventory.get("disks", [])),
        ))

        connection.commit()

    return get_server_infrastructure(server_id)


def get_server_infrastructure(server_id):
    """Retrieve the latest infrastructure inventory for a server."""

    with get_connection() as connection:
        row = connection.execute("""
            SELECT *
            FROM server_infrastructure
            WHERE server_id = ?
        """, (server_id,)).fetchone()

    if row is None:
        return None

    inventory = dict(row)

    try:
        inventory["disks"] = json.loads(inventory.pop("disks_json", "[]") or "[]")
    except (TypeError, json.JSONDecodeError):
        inventory["disks"] = []

    return inventory
