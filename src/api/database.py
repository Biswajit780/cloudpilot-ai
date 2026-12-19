import sqlite3
from pathlib import Path
from datetime import datetime, timezone

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DB_FILE = DATA_DIR / "cloudpilot.db"


def get_connection():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(DB_FILE)
    connection.row_factory = sqlite3.Row

    return connection


def initialize_database():
    with get_connection() as connection:

        # Existing incident acknowledgment table
        connection.execute("""
            CREATE TABLE IF NOT EXISTS incident_acknowledgments (
                incident_id TEXT PRIMARY KEY,
                acknowledged INTEGER NOT NULL DEFAULT 1,
                acknowledged_by TEXT NOT NULL,
                acknowledged_at TEXT NOT NULL
            )
        """)

        # Registered monitoring servers
        connection.execute("""
            CREATE TABLE IF NOT EXISTS servers (
                server_id TEXT PRIMARY KEY,
                hostname TEXT NOT NULL,
                ip_address TEXT,
                platform TEXT,
                agent_version TEXT,
                registered_at TEXT NOT NULL,
                last_seen TEXT,
                status TEXT NOT NULL DEFAULT 'OFFLINE'
            )
        """)

        # Add infrastructure metadata to existing server records
        server_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(servers)"
            ).fetchall()
        }

        if "environment" not in server_columns:
            connection.execute("""
                ALTER TABLE servers
                ADD COLUMN environment TEXT NOT NULL DEFAULT 'Unassigned'
            """)

        if "server_group" not in server_columns:
            connection.execute("""
                ALTER TABLE servers
                ADD COLUMN server_group TEXT NOT NULL DEFAULT 'Default'
            """)

        # Historical metrics collected from servers
        connection.execute("""
            CREATE TABLE IF NOT EXISTS server_metrics (
                metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
                server_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                cpu_usage REAL,
                memory_usage REAL,
                available_memory_mb REAL,
                disk_usage REAL,
                network_sent_bytes INTEGER,
                network_recv_bytes INTEGER,
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id)
                    ON DELETE CASCADE
            )
        """)

        # Improve metric history lookup performance
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_server_metrics_server_time
            ON server_metrics(server_id, timestamp)
        """)

        # Historical gateway and DNS network diagnostics
        connection.execute("""
            CREATE TABLE IF NOT EXISTS server_network_diagnostics (
                diagnostic_id INTEGER PRIMARY KEY AUTOINCREMENT,
                server_id TEXT NOT NULL,
                checked_at TEXT NOT NULL,
                gateway TEXT,
                gateway_status TEXT,
                gateway_latency_ms REAL,
                gateway_packet_loss_percent REAL,
                dns_status TEXT,
                dns_hostname TEXT,
                dns_resolution_time_ms REAL,
                dns_resolved_addresses_json TEXT NOT NULL DEFAULT '[]',
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_network_diagnostics_server_time
            ON server_network_diagnostics(server_id, checked_at)
        """)

        # Per-interface network traffic history and calculated throughput
        connection.execute("""
            CREATE TABLE IF NOT EXISTS server_network_traffic (
                traffic_id INTEGER PRIMARY KEY AUTOINCREMENT,
                server_id TEXT NOT NULL,
                interface_name TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                bytes_received INTEGER NOT NULL DEFAULT 0,
                bytes_sent INTEGER NOT NULL DEFAULT 0,
                packets_received INTEGER NOT NULL DEFAULT 0,
                packets_sent INTEGER NOT NULL DEFAULT 0,
                download_mbps REAL NOT NULL DEFAULT 0,
                upload_mbps REAL NOT NULL DEFAULT 0,
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_network_traffic_server_interface_time
            ON server_network_traffic(server_id, interface_name, timestamp)
        """)

                # Server-specific incident history and acknowledgment
        connection.execute("""
            CREATE TABLE IF NOT EXISTS server_incidents (
                incident_id TEXT PRIMARY KEY,
                server_id TEXT NOT NULL,
                component TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                message TEXT NOT NULL,
                current_value REAL,
                threshold_value REAL,
                first_observed TEXT NOT NULL,
                last_observed TEXT NOT NULL,
                event_count INTEGER NOT NULL DEFAULT 1,
                acknowledged INTEGER NOT NULL DEFAULT 0,
                acknowledged_by TEXT,
                acknowledged_at TEXT,
                resolved_at TEXT,
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id)
                    ON DELETE CASCADE
            )
        """)

        # Speed up server incident history queries
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_server_incidents_server_time
            ON server_incidents(server_id, first_observed)
        """)

        # Prevent duplicate active incidents for the same component
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_server_incident
            ON server_incidents(server_id, component)
            WHERE status = 'ACTIVE'
        """)

        # Chronological event history for server incidents
        connection.execute("""
            CREATE TABLE IF NOT EXISTS server_incident_events (
                event_id TEXT PRIMARY KEY,
                incident_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                message TEXT NOT NULL,
                actor TEXT,
                created_at TEXT NOT NULL,
                FOREIGN KEY (incident_id)
                    REFERENCES server_incidents(incident_id)
                    ON DELETE CASCADE
            )
        """)

        # Speed up incident timeline queries
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_server_incident_events_timeline
            ON server_incident_events(incident_id, created_at)
        """)

        # Historical forecasting snapshots
        connection.execute("""
            CREATE TABLE IF NOT EXISTS forecast_snapshots (
                snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                server_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                risk_score INTEGER,
                risk_level TEXT NOT NULL,
                primary_risk TEXT,
                predictions_json TEXT NOT NULL,
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_forecast_snapshots_server_time
            ON forecast_snapshots(server_id, timestamp)
        """)

        # Persistent early-warning alerts
        connection.execute("""
            CREATE TABLE IF NOT EXISTS forecast_alerts (
                alert_id TEXT PRIMARY KEY,
                server_id TEXT NOT NULL,
                component TEXT NOT NULL,
                alert_type TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                message TEXT NOT NULL,
                current_value REAL,
                threshold_value REAL,
                estimated_minutes REAL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL,
                acknowledged_by TEXT,
                acknowledged_at TEXT,
                resolved_at TEXT,
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_forecast_alerts_server_status
            ON forecast_alerts(server_id, status)
        """)

        # Prevent duplicate active alerts for the same resource and type
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_forecast_alert
            ON forecast_alerts(server_id, component, alert_type)
            WHERE status = 'ACTIVE'
        """)

        # Latest infrastructure inventory for each monitored server
        connection.execute("""
            CREATE TABLE IF NOT EXISTS server_infrastructure (
                server_id TEXT PRIMARY KEY,
                os_name TEXT,
                os_version TEXT,
                os_id TEXT,
                kernel_version TEXT,
                architecture TEXT,
                cpu_model TEXT,
                cpu_physical_cores INTEGER,
                cpu_logical_cores INTEGER,
                total_memory_mb REAL,
                total_memory_gb REAL,
                uptime_seconds INTEGER,
                discovered_at TEXT NOT NULL,
                disks_json TEXT NOT NULL DEFAULT '[]',
                network_interfaces_json TEXT NOT NULL DEFAULT '[]',
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id)
                    ON DELETE CASCADE
            )
        """)

        # Migrate existing infrastructure tables to support disk inventory.
        infrastructure_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(server_infrastructure)"
            ).fetchall()
        }

        if "disks_json" not in infrastructure_columns:
            connection.execute("""
                ALTER TABLE server_infrastructure
                ADD COLUMN disks_json TEXT NOT NULL DEFAULT '[]'
            """)

        if "network_interfaces_json" not in infrastructure_columns:
            connection.execute("""
                ALTER TABLE server_infrastructure
                ADD COLUMN network_interfaces_json TEXT NOT NULL DEFAULT '[]'
            """)

        connection.commit()

def get_all_acknowledgments():
    with get_connection() as connection:
        rows = connection.execute("""
            SELECT *
            FROM incident_acknowledgments
        """).fetchall()

    return {
        row["incident_id"]: {
            "acknowledged": bool(row["acknowledged"]),
            "acknowledged_by": row["acknowledged_by"],
            "acknowledged_at": row["acknowledged_at"]
        }
        for row in rows
    }


def save_acknowledgment(incident_id, acknowledged_by):
    acknowledged_at = datetime.now(timezone.utc).isoformat()

    with get_connection() as connection:
        connection.execute("""
            INSERT INTO incident_acknowledgments (
                incident_id,
                acknowledged,
                acknowledged_by,
                acknowledged_at
            )
            VALUES (?, 1, ?, ?)
            ON CONFLICT(incident_id)
            DO UPDATE SET
                acknowledged = 1,
                acknowledged_by = excluded.acknowledged_by,
                acknowledged_at = excluded.acknowledged_at
        """, (
            incident_id,
            acknowledged_by,
            acknowledged_at
        ))

        connection.commit()

    return {
        "incident_id": incident_id,
        "acknowledged": True,
        "acknowledged_by": acknowledged_by,
        "acknowledged_at": acknowledged_at
    }


def remove_acknowledgment(incident_id):
    with get_connection() as connection:
        cursor = connection.execute("""
            DELETE FROM incident_acknowledgments
            WHERE incident_id = ?
        """, (incident_id,))

        connection.commit()

    return cursor.rowcount > 0
