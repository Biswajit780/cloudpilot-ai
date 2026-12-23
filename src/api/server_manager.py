import json
from datetime import datetime, timezone, timedelta

from src.api.database import get_connection


STALE_THRESHOLD_SECONDS = 30
OFFLINE_THRESHOLD_SECONDS = 60

def calculate_agent_health(last_seen, now=None):
    """Calculate agent health from its most recent heartbeat."""

    if not last_seen:
        return {
            "agent_health": "UNKNOWN",
            "heartbeat_age_seconds": None,
        }

    try:
        heartbeat_time = datetime.fromisoformat(
            last_seen.replace("Z", "+00:00")
        )

        if heartbeat_time.tzinfo is None:
            heartbeat_time = heartbeat_time.replace(
                tzinfo=timezone.utc
            )

        current_time = now or datetime.now(timezone.utc)

        age_seconds = max(
            0,
            int((current_time - heartbeat_time).total_seconds())
        )

    except (ValueError, TypeError):
        return {
            "agent_health": "UNKNOWN",
            "heartbeat_age_seconds": None,
        }

    if age_seconds <= STALE_THRESHOLD_SECONDS:
        health = "ONLINE"
    elif age_seconds <= OFFLINE_THRESHOLD_SECONDS:
        health = "STALE"
    else:
        health = "OFFLINE"

    return {
        "agent_health": health,
        "heartbeat_age_seconds": age_seconds,
    }

def receive_heartbeat(data, network_interfaces=None):
    """Register a server, save metrics and calculate per-interface traffic."""

    timestamp = data["timestamp"]
    network_interfaces = network_interfaces or []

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

        current_time = datetime.fromisoformat(timestamp)

        for interface in network_interfaces:
            interface_name = interface.get("name")

            if not interface_name:
                continue

            current_rx = max(0, int(interface.get("bytes_received") or 0))
            current_tx = max(0, int(interface.get("bytes_sent") or 0))

            previous = connection.execute("""
                SELECT timestamp, bytes_received, bytes_sent
                FROM server_network_traffic
                WHERE server_id = ? AND interface_name = ?
                ORDER BY traffic_id DESC
                LIMIT 1
            """, (data["server_id"], interface_name)).fetchone()

            download_mbps = 0.0
            upload_mbps = 0.0

            if previous:
                previous_time = datetime.fromisoformat(previous["timestamp"])
                elapsed = (current_time - previous_time).total_seconds()

                if elapsed > 0:
                    previous_rx = int(previous["bytes_received"])
                    previous_tx = int(previous["bytes_sent"])

                    if current_rx >= previous_rx:
                        download_mbps = (
                            (current_rx - previous_rx) * 8
                            / elapsed / 1_000_000
                        )

                    if current_tx >= previous_tx:
                        upload_mbps = (
                            (current_tx - previous_tx) * 8
                            / elapsed / 1_000_000
                        )

            connection.execute("""
                INSERT INTO server_network_traffic (
                    server_id,
                    interface_name,
                    timestamp,
                    bytes_received,
                    bytes_sent,
                    packets_received,
                    packets_sent,
                    download_mbps,
                    upload_mbps
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                data["server_id"],
                interface_name,
                timestamp,
                current_rx,
                current_tx,
                max(0, int(interface.get("packets_received") or 0)),
                max(0, int(interface.get("packets_sent") or 0)),
                round(download_mbps, 4),
                round(upload_mbps, 4)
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

        health = calculate_agent_health(server.get("last_seen"))

        server.update(health)
        server["last_heartbeat"] = server.get("last_seen")
        server["heartbeat_threshold_seconds"] = OFFLINE_THRESHOLD_SECONDS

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


def get_server_network_traffic(server_id, limit=100, interface_name=None):
    """Return recent per-interface network traffic history."""

    limit = max(1, min(limit, 1000))

    with get_connection() as connection:
        server = connection.execute("""
            SELECT server_id, hostname
            FROM servers
            WHERE server_id = ?
        """, (server_id,)).fetchone()

        if server is None:
            return None

        if interface_name:
            rows = connection.execute("""
                SELECT *
                FROM server_network_traffic
                WHERE server_id = ? AND interface_name = ?
                ORDER BY traffic_id DESC
                LIMIT ?
            """, (server_id, interface_name, limit)).fetchall()
        else:
            rows = connection.execute("""
                SELECT *
                FROM server_network_traffic
                WHERE server_id = ?
                ORDER BY traffic_id DESC
                LIMIT ?
            """, (server_id, limit)).fetchall()

    records = [dict(row) for row in reversed(rows)]

    return {
        "server": dict(server),
        "count": len(records),
        "traffic": records,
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
                disks_json,
                network_interfaces_json,
                default_gateways_json,
                network_routes_json,
                dns_configuration_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)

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
                disks_json = excluded.disks_json,
                network_interfaces_json = excluded.network_interfaces_json,
                default_gateways_json = excluded.default_gateways_json,
                network_routes_json = excluded.network_routes_json,
                dns_configuration_json = excluded.dns_configuration_json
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
            json.dumps(inventory.get("network_interfaces", [])),
            json.dumps(inventory.get("default_gateways", [])),
            json.dumps(inventory.get("network_routes", [])),
            json.dumps(inventory.get("dns_configuration", {})),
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

    try:
        inventory["network_interfaces"] = json.loads(
            inventory.pop("network_interfaces_json", "[]") or "[]"
        )
    except (TypeError, json.JSONDecodeError):
        inventory["network_interfaces"] = []

    try:
        inventory["default_gateways"] = json.loads(
            inventory.pop("default_gateways_json", "[]") or "[]"
        )
    except (TypeError, json.JSONDecodeError):
        inventory["default_gateways"] = []

    try:
        inventory["network_routes"] = json.loads(
            inventory.pop("network_routes_json", "[]") or "[]"
        )
    except (TypeError, json.JSONDecodeError):
        inventory["network_routes"] = []

    try:
        inventory["dns_configuration"] = json.loads(
            inventory.pop("dns_configuration_json", "{}") or "{}"
        )
    except (TypeError, json.JSONDecodeError):
        inventory["dns_configuration"] = {}

    return inventory


def save_network_diagnostics(server_id, diagnostics):
    """Persist gateway and DNS diagnostic results."""

    if not diagnostics:
        return None

    gateway_check = diagnostics.get("gateway_check") or {}
    dns_check = diagnostics.get("dns_check") or {}

    with get_connection() as connection:
        server = connection.execute("""
            SELECT server_id
            FROM servers
            WHERE server_id = ?
        """, (server_id,)).fetchone()

        if server is None:
            return None

        existing = connection.execute("""
            SELECT diagnostic_id
            FROM server_network_diagnostics
            WHERE server_id = ? AND checked_at = ?
            LIMIT 1
        """, (server_id, diagnostics.get("checked_at"))).fetchone()

        if existing:
            return {"saved": False, "duplicate": True}

        connection.execute("""
            INSERT INTO server_network_diagnostics (
                server_id,
                checked_at,
                gateway,
                gateway_status,
                gateway_latency_ms,
                gateway_packet_loss_percent,
                dns_status,
                dns_hostname,
                dns_resolution_time_ms,
                dns_resolved_addresses_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            server_id,
            diagnostics.get("checked_at"),
            diagnostics.get("gateway"),
            gateway_check.get("status"),
            gateway_check.get("latency_ms"),
            gateway_check.get("packet_loss_percent"),
            dns_check.get("status"),
            dns_check.get("hostname"),
            dns_check.get("resolution_time_ms"),
            json.dumps(dns_check.get("resolved_addresses") or []),
        ))

    return {"saved": True}


def get_server_network_diagnostics(server_id, limit=100):
    """Return recent gateway and DNS diagnostic history."""

    limit = max(1, min(limit, 1000))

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
            FROM server_network_diagnostics
            WHERE server_id = ?
            ORDER BY diagnostic_id DESC
            LIMIT ?
        """, (server_id, limit)).fetchall()

    records = []

    for row in reversed(rows):
        record = dict(row)
        record["dns_resolved_addresses"] = json.loads(
            record.pop("dns_resolved_addresses_json") or "[]"
        )
        records.append(record)

    return {
        "server": dict(server),
        "count": len(records),
        "diagnostics": records,
    }
