import sqlite3
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
DB_FILE = DATA_DIR / "cloudpilot.db"

SQLITE_BUSY_TIMEOUT_MS = 15000


@contextmanager
def get_connection():
    """Provide a transaction-safe SQLite connection."""

    DATA_DIR.mkdir(parents=True, exist_ok=True)

    connection = sqlite3.connect(
        DB_FILE,
        timeout=SQLITE_BUSY_TIMEOUT_MS / 1000,
    )

    connection.row_factory = sqlite3.Row

    try:
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(
            f"PRAGMA busy_timeout = {SQLITE_BUSY_TIMEOUT_MS}"
        )

        yield connection
        connection.commit()

    except Exception:
        connection.rollback()
        raise

    finally:
        connection.close()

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

                # Registered websites and API endpoints for availability monitoring.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS monitored_services (
                service_id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                url TEXT NOT NULL,
                interval_seconds INTEGER NOT NULL DEFAULT 60,
                timeout_seconds INTEGER NOT NULL DEFAULT 10,
                expected_status_code INTEGER NOT NULL DEFAULT 200,
                enabled INTEGER NOT NULL DEFAULT 1,
                failure_count INTEGER NOT NULL DEFAULT 0,
                success_count INTEGER NOT NULL DEFAULT 0,
                last_status TEXT NOT NULL DEFAULT 'UNKNOWN',
                last_checked_at TEXT,
                last_response_time_ms REAL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_monitored_services_enabled
            ON monitored_services(enabled, last_checked_at)
        """)

        # Historical HTTP availability check results.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS service_check_results (
                check_id TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                checked_at TEXT NOT NULL,
                status TEXT NOT NULL,
                is_available INTEGER NOT NULL,
                http_status_code INTEGER,
                response_time_ms REAL,
                error_type TEXT,
                error_message TEXT,
                FOREIGN KEY (service_id)
                    REFERENCES monitored_services(service_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_service_checks_service_time
            ON service_check_results(service_id, checked_at DESC)
        """)

        # Dedicated incidents for monitored service outages.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS service_incidents (
                incident_id TEXT PRIMARY KEY,
                service_id TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'CRITICAL',
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                message TEXT NOT NULL,
                first_observed TEXT NOT NULL,
                last_observed TEXT NOT NULL,
                resolved_at TEXT,
                event_count INTEGER NOT NULL DEFAULT 1,
                FOREIGN KEY (service_id)
                    REFERENCES monitored_services(service_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_service_incidents_status_time
            ON service_incidents(status, first_observed DESC)
        """)

        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_service_incident
            ON service_incidents(service_id)
            WHERE status = 'ACTIVE'
        """)

        # Chronological service incident events.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS service_incident_events (
                event_id TEXT PRIMARY KEY,
                incident_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (incident_id)
                    REFERENCES service_incidents(incident_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_service_incident_events_timeline
            ON service_incident_events(incident_id, created_at)
        """)

        # Persistent administrator notifications.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS notifications (
                notification_id TEXT PRIMARY KEY,
                source_type TEXT NOT NULL,
                source_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                title TEXT NOT NULL,
                message TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'INFO',
                created_at TEXT NOT NULL,
                is_read INTEGER NOT NULL DEFAULT 0,
                read_at TEXT,
                UNIQUE(source_type, source_id, event_type)
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_notifications_created
            ON notifications(created_at DESC)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_notifications_unread
            ON notifications(is_read, created_at DESC)
        """)

        # Persistent administrator notification preferences.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS notification_preferences (
                preference_id TEXT PRIMARY KEY,
                enabled_severities_json TEXT NOT NULL
                    DEFAULT '["CRITICAL","HIGH","MEDIUM","WARNING","INFO","LOW"]',
                updated_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            INSERT OR IGNORE INTO notification_preferences (
                preference_id,
                enabled_severities_json,
                updated_at
            )
            VALUES (
                'default',
                '["CRITICAL","HIGH","MEDIUM","WARNING","INFO","LOW"]',
                ?
            )
        """, (datetime.now(timezone.utc).isoformat(),))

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

        if "default_gateways_json" not in infrastructure_columns:
            connection.execute("""
                ALTER TABLE server_infrastructure
                ADD COLUMN default_gateways_json TEXT NOT NULL DEFAULT '[]'
            """)

        if "network_routes_json" not in infrastructure_columns:
            connection.execute("""
                ALTER TABLE server_infrastructure
                ADD COLUMN network_routes_json TEXT NOT NULL DEFAULT '[]'
            """)

        if "dns_configuration_json" not in infrastructure_columns:
            connection.execute("""
                ALTER TABLE server_infrastructure
                ADD COLUMN dns_configuration_json TEXT NOT NULL DEFAULT '{}'
            """)

        # Current discovered infrastructure components.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS infrastructure_components (
                component_id TEXT PRIMARY KEY,
                server_id TEXT NOT NULL,
                component_type TEXT NOT NULL,
                component_key TEXT NOT NULL,
                name TEXT NOT NULL,
                status TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}',
                fingerprint TEXT NOT NULL,
                first_seen TEXT NOT NULL,
                last_seen TEXT NOT NULL,
                removed_at TEXT,
                UNIQUE(server_id, component_type, component_key),
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_infrastructure_components_type
            ON infrastructure_components(component_type, removed_at)
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_infrastructure_components_server
            ON infrastructure_components(server_id, removed_at)
        """)

        # Append-only infrastructure change history.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS infrastructure_change_events (
                event_id TEXT PRIMARY KEY,
                component_id TEXT NOT NULL,
                server_id TEXT NOT NULL,
                component_type TEXT NOT NULL,
                component_key TEXT NOT NULL,
                event_type TEXT NOT NULL,
                name TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL,
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id)
                    ON DELETE CASCADE
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_infrastructure_changes_time
            ON infrastructure_change_events(created_at DESC)
        """)

        # v2: preserve before/after values for new infrastructure events.
        event_columns = {
            row["name"]
            for row in connection.execute(
                "PRAGMA table_info(infrastructure_change_events)"
            ).fetchall()
        }
        if "previous_details_json" not in event_columns:
            connection.execute("""
                ALTER TABLE infrastructure_change_events
                ADD COLUMN previous_details_json TEXT NOT NULL DEFAULT '{}'
            """)

        # First-seen configuration baseline for each discovered component.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS infrastructure_baselines (
                component_id TEXT PRIMARY KEY,
                server_id TEXT NOT NULL,
                component_type TEXT NOT NULL,
                component_key TEXT NOT NULL,
                details_json TEXT NOT NULL DEFAULT '{}',
                status TEXT NOT NULL,
                captured_at TEXT NOT NULL,
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id)
                    ON DELETE CASCADE
            )
        """)

        # Persistent security audit trail.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS security_audit_events (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                event_type TEXT NOT NULL,
                outcome TEXT NOT NULL,
                severity TEXT NOT NULL DEFAULT 'INFO',
                actor TEXT,
                source_ip TEXT,
                details_json TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL
            )
        """)

        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_security_audit_created
            ON security_audit_events(created_at DESC)
        """)


        # Persistent per-server container telemetry.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS container_metrics_history (
                metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
                server_id TEXT NOT NULL,
                container_id TEXT NOT NULL,
                container_name TEXT NOT NULL,
                image TEXT,
                timestamp TEXT NOT NULL,
                state TEXT,
                health TEXT,
                status TEXT,
                cpu_percent REAL,
                memory_percent REAL,
                memory_usage_bytes INTEGER,
                memory_limit_bytes INTEGER,
                network_rx_bytes INTEGER,
                network_tx_bytes INTEGER,
                network_rx_bytes_per_sec REAL,
                network_tx_bytes_per_sec REAL,
                restart_count INTEGER,
                pids INTEGER,
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id) ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_container_metrics_history
            ON container_metrics_history(
                server_id, container_id, timestamp
            )
        """)

        # Container incident lifecycle and event timeline.
        connection.execute("""
            CREATE TABLE IF NOT EXISTS container_incidents (
                incident_id TEXT PRIMARY KEY,
                server_id TEXT NOT NULL,
                container_id TEXT NOT NULL,
                container_name TEXT NOT NULL,
                component TEXT NOT NULL,
                severity TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'ACTIVE',
                message TEXT NOT NULL,
                current_value REAL,
                threshold_value REAL,
                first_observed TEXT NOT NULL,
                last_observed TEXT NOT NULL,
                event_count INTEGER NOT NULL DEFAULT 1,
                recovery_count INTEGER NOT NULL DEFAULT 0,
                acknowledged INTEGER NOT NULL DEFAULT 0,
                acknowledged_by TEXT,
                acknowledged_at TEXT,
                resolved_at TEXT,
                FOREIGN KEY (server_id)
                    REFERENCES servers(server_id) ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_container_incidents_server_time
            ON container_incidents(server_id, last_observed)
        """)
        connection.execute("""
            CREATE UNIQUE INDEX IF NOT EXISTS idx_active_container_incident
            ON container_incidents(server_id, container_id, component)
            WHERE status = 'ACTIVE'
        """)
        connection.execute("""
            CREATE TABLE IF NOT EXISTS container_incident_events (
                event_id TEXT PRIMARY KEY,
                incident_id TEXT NOT NULL,
                event_type TEXT NOT NULL,
                message TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (incident_id)
                    REFERENCES container_incidents(incident_id)
                    ON DELETE CASCADE
            )
        """)
        connection.execute("""
            CREATE INDEX IF NOT EXISTS idx_container_incident_events
            ON container_incident_events(incident_id, created_at)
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
