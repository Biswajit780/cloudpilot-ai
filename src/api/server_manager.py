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
    """Return all registered servers."""

    offline_before = (
        datetime.now(timezone.utc)
        - timedelta(seconds=OFFLINE_THRESHOLD_SECONDS)
    ).isoformat()

    with get_connection() as connection:

        connection.execute("""
            UPDATE servers
            SET status = 'OFFLINE'
            WHERE last_seen < ?
        """, (offline_before,))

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

    return [dict(row) for row in rows]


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
