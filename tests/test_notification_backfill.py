import sqlite3
from datetime import datetime, timedelta, timezone

from src.api.notification_manager import backfill_active_notifications


def create_test_database():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row

    connection.executescript("""
        CREATE TABLE servers (
            server_id TEXT PRIMARY KEY,
            hostname TEXT NOT NULL
        );

        CREATE TABLE server_incidents (
            incident_id TEXT PRIMARY KEY,
            server_id TEXT NOT NULL,
            component TEXT NOT NULL,
            severity TEXT NOT NULL,
            status TEXT NOT NULL,
            message TEXT NOT NULL,
            first_observed TEXT NOT NULL,
            acknowledged INTEGER DEFAULT 0
        );

        CREATE TABLE forecast_alerts (
            alert_id TEXT PRIMARY KEY,
            server_id TEXT NOT NULL,
            component TEXT NOT NULL,
            severity TEXT NOT NULL,
            status TEXT NOT NULL,
            message TEXT NOT NULL,
            created_at TEXT NOT NULL
        );

        CREATE TABLE notifications (
            notification_id TEXT PRIMARY KEY,
            source_type TEXT NOT NULL,
            source_id TEXT NOT NULL,
            event_type TEXT NOT NULL,
            title TEXT NOT NULL,
            message TEXT NOT NULL,
            severity TEXT NOT NULL,
            created_at TEXT NOT NULL,
            is_read INTEGER DEFAULT 0,
            read_at TEXT,
            UNIQUE(source_type, source_id, event_type)
        );
    """)

    return connection


def recent_timestamp():
    return datetime.now(timezone.utc).isoformat()


def test_backfills_active_server_incidents():
    connection = create_test_database()

    timestamp = recent_timestamp()

    connection.execute("""
        INSERT INTO servers (server_id, hostname)
        VALUES ('server-1', 'ubuntu-test')
    """)

    connection.execute("""
        INSERT INTO server_incidents (
            incident_id, server_id, component,
            severity, status, message, first_observed
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        "incident-1", "server-1", "CPU",
        "CRITICAL", "ACTIVE", "CPU usage is high.", timestamp
    ))

    created = backfill_active_notifications(connection)

    assert created == 1

    notification = connection.execute("""
        SELECT * FROM notifications
    """).fetchone()

    assert notification["source_type"] == "SERVER_INCIDENT"
    assert notification["source_id"] == "incident-1"
    assert notification["severity"] == "CRITICAL"
    assert notification["created_at"] == timestamp
    assert "ubuntu-test" in notification["message"]

    connection.close()


def test_backfills_acknowledged_forecast_alerts():
    connection = create_test_database()

    timestamp = recent_timestamp()

    connection.execute("""
        INSERT INTO servers (server_id, hostname)
        VALUES ('server-1', 'ubuntu-test')
    """)

    connection.execute("""
        INSERT INTO forecast_alerts (
            alert_id, server_id, component,
            severity, status, message, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        "forecast-1", "server-1", "Memory",
        "HIGH", "ACKNOWLEDGED", "Memory exhaustion predicted.", timestamp
    ))

    created = backfill_active_notifications(connection)

    assert created == 1

    notification = connection.execute("""
        SELECT * FROM notifications
    """).fetchone()

    assert notification["source_type"] == "FORECAST_ALERT"
    assert notification["source_id"] == "forecast-1"
    assert notification["severity"] == "HIGH"
    assert notification["created_at"] == timestamp

    connection.close()


def test_backfill_does_not_create_duplicates():
    connection = create_test_database()

    timestamp = recent_timestamp()

    connection.execute("""
        INSERT INTO server_incidents (
            incident_id, server_id, component,
            severity, status, message, first_observed
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        "incident-1", "server-1", "Disk",
        "HIGH", "ACTIVE", "Disk usage is high.", timestamp
    ))

    first_run = backfill_active_notifications(connection)
    second_run = backfill_active_notifications(connection)

    total = connection.execute("""
        SELECT COUNT(*) FROM notifications
    """).fetchone()[0]

    assert first_run == 1
    assert second_run == 0
    assert total == 1

    connection.close()


def test_backfill_ignores_resolved_records():
    connection = create_test_database()

    timestamp = recent_timestamp()

    connection.execute("""
        INSERT INTO server_incidents (
            incident_id, server_id, component,
            severity, status, message, first_observed
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        "incident-resolved", "server-1", "CPU",
        "CRITICAL", "RESOLVED", "Recovered.", timestamp
    ))

    connection.execute("""
        INSERT INTO forecast_alerts (
            alert_id, server_id, component,
            severity, status, message, created_at
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        "forecast-resolved", "server-1", "Memory",
        "HIGH", "RESOLVED", "Recovered.", timestamp
    ))

    created = backfill_active_notifications(connection)

    assert created == 0

    total = connection.execute("""
        SELECT COUNT(*) FROM notifications
    """).fetchone()[0]

    assert total == 0

    connection.close()


def test_backfill_ignores_records_older_than_90_days():
    connection = create_test_database()

    old_timestamp = (
        datetime.now(timezone.utc) - timedelta(days=100)
    ).isoformat()

    connection.execute("""
        INSERT INTO server_incidents (
            incident_id, server_id, component,
            severity, status, message, first_observed
        )
        VALUES (?, ?, ?, ?, ?, ?, ?)
    """, (
        "old-incident", "server-1", "CPU",
        "HIGH", "ACTIVE", "Old incident.", old_timestamp
    ))

    created = backfill_active_notifications(connection)

    assert created == 0

    connection.close()
