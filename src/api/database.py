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
