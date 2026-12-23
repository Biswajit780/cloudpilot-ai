import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

import pytest

from src.api import forecast_manager


SERVER_ID = "test-forecast-server"


@pytest.fixture
def test_db(tmp_path, monkeypatch):
    """Provide an isolated SQLite database for every test."""

    db_path = tmp_path / "forecast_test.db"

    with sqlite3.connect(db_path) as connection:
        connection.executescript("""
            CREATE TABLE servers (
                server_id TEXT PRIMARY KEY,
                hostname TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'ONLINE'
            );

            CREATE TABLE notifications (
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
            );

            CREATE TABLE forecast_snapshots (
                snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                server_id TEXT NOT NULL,
                timestamp TEXT NOT NULL,
                risk_score INTEGER,
                risk_level TEXT NOT NULL,
                primary_risk TEXT,
                predictions_json TEXT NOT NULL,
                FOREIGN KEY (server_id) REFERENCES servers(server_id)
            );

            CREATE TABLE forecast_alerts (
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
                FOREIGN KEY (server_id) REFERENCES servers(server_id)
            );

            CREATE INDEX idx_forecast_snapshots_server_time
            ON forecast_snapshots(server_id, timestamp);

            CREATE INDEX idx_forecast_alerts_server_status
            ON forecast_alerts(server_id, status);

            CREATE UNIQUE INDEX idx_active_forecast_alert
            ON forecast_alerts(server_id, component, alert_type)
            WHERE status = 'ACTIVE';
        """)

        connection.execute(
            "INSERT INTO servers (server_id, hostname, status) VALUES (?, ?, ?)",
            (SERVER_ID, "Test Ubuntu", "ONLINE"),
        )

    @contextmanager
    def temporary_connection():
        connection = sqlite3.connect(db_path)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")

        try:
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    monkeypatch.setattr(
        forecast_manager,
        "get_connection",
        temporary_connection,
    )

    return db_path


def make_metrics(values, interval_minutes=1):
    """Generate recent resource metrics with predictable trends."""

    now = datetime.now(timezone.utc)

    return [
        {
            "timestamp": (
                now - timedelta(
                    minutes=(len(values) - index - 1) * interval_minutes
                )
            ).isoformat(),
            "cpu_usage": value,
            "memory_usage": value,
            "disk_usage": value,
        }
        for index, value in enumerate(values)
    ]


def query_db(db_path, query, params=()):
    with sqlite3.connect(db_path) as connection:
        connection.row_factory = sqlite3.Row
        return connection.execute(query, params).fetchall()


def test_empty_metrics_do_not_create_snapshot(test_db):
    result = forecast_manager.process_server_forecast(SERVER_ID, [])

    assert result is None

    rows = query_db(test_db, "SELECT * FROM forecast_snapshots")
    assert len(rows) == 0


def test_forecast_snapshot_and_alerts_are_saved(test_db):
    metrics = make_metrics([75, 77, 79, 81, 83])

    result = forecast_manager.process_server_forecast(
        SERVER_ID, metrics
    )

    assert result["status"] == "ANALYZED"
    assert result["risk_level"] == "HIGH"

    snapshots = query_db(test_db, "SELECT * FROM forecast_snapshots")
    alerts = query_db(test_db, "SELECT * FROM forecast_alerts")

    assert len(snapshots) == 1
    assert len(alerts) == 3
    assert all(alert["status"] == "ACTIVE" for alert in alerts)

    notifications = query_db(
        test_db,
        "SELECT * FROM notifications WHERE event_type = 'CREATED'",
    )
    assert len(notifications) == 3
    assert all(
        item["source_type"] == "FORECAST_ALERT"
        for item in notifications
    )


def test_repeated_forecast_updates_existing_alerts(test_db):
    metrics = make_metrics([75, 77, 79, 81, 83])

    forecast_manager.process_server_forecast(SERVER_ID, metrics)
    forecast_manager.process_server_forecast(SERVER_ID, metrics)

    snapshots = query_db(test_db, "SELECT * FROM forecast_snapshots")
    alerts = query_db(test_db, "SELECT * FROM forecast_alerts")

    assert len(snapshots) == 2
    assert len(alerts) == 3

    notifications = query_db(
        test_db,
        "SELECT * FROM notifications",
    )
    assert len(notifications) == 3


def test_alert_acknowledgment(test_db):
    metrics = make_metrics([75, 77, 79, 81, 83])
    forecast_manager.process_server_forecast(SERVER_ID, metrics)

    alerts = query_db(
        test_db,
        "SELECT * FROM forecast_alerts LIMIT 1",
    )
    alert_id = alerts[0]["alert_id"]

    result = forecast_manager.acknowledge_forecast_alert(
        alert_id, "Test Engineer"
    )

    assert result is not None
    assert result["status"] == "ACKNOWLEDGED"
    assert result["acknowledged_by"] == "Test Engineer"
    assert result["acknowledged_at"] is not None

    # A later forecast must not reset an acknowledged alert to ACTIVE.
    forecast_manager.process_server_forecast(SERVER_ID, metrics)

    updated = query_db(
        test_db,
        "SELECT * FROM forecast_alerts WHERE alert_id = ?",
        (alert_id,),
    )

    assert updated[0]["status"] == "ACKNOWLEDGED"


def test_normal_usage_resolves_existing_alerts(test_db):
    risky_metrics = make_metrics([75, 77, 79, 81, 83])
    normal_metrics = make_metrics([40, 40, 40, 40, 40])

    forecast_manager.process_server_forecast(SERVER_ID, risky_metrics)
    forecast_manager.process_server_forecast(SERVER_ID, normal_metrics)

    alerts = query_db(test_db, "SELECT * FROM forecast_alerts")

    assert len(alerts) == 3
    assert all(alert["status"] == "RESOLVED" for alert in alerts)
    assert all(alert["resolved_at"] is not None for alert in alerts)

    notifications = query_db(
        test_db,
        "SELECT event_type FROM notifications",
    )
    assert len(notifications) == 6
    assert sum(
        item["event_type"] == "CREATED"
        for item in notifications
    ) == 3
    assert sum(
        item["event_type"] == "RESOLVED"
        for item in notifications
    ) == 3


def test_forecast_summary_returns_server_and_risk(test_db):
    metrics = make_metrics([75, 77, 79, 81, 83])
    forecast_manager.process_server_forecast(SERVER_ID, metrics)

    result = forecast_manager.get_forecast_summary()

    assert result["server_count"] == 1
    assert result["highest_risk"]["hostname"] == "Test Ubuntu"
    assert result["alerts"]["total"] == 3


def test_forecast_history_returns_saved_snapshots(test_db):
    metrics = make_metrics([75, 77, 79, 81, 83])
    forecast_manager.process_server_forecast(SERVER_ID, metrics)

    result = forecast_manager.get_forecast_history(
        server_id=SERVER_ID,
        hours=24,
    )

    assert result["count"] == 1
    assert result["history"][0]["server_id"] == SERVER_ID
    assert "predictions" in result["history"][0]


def test_alert_status_filter(test_db):
    metrics = make_metrics([75, 77, 79, 81, 83])
    forecast_manager.process_server_forecast(SERVER_ID, metrics)

    result = forecast_manager.get_forecast_alerts("ACTIVE")

    assert result["count"] == 3
    assert all(alert["status"] == "ACTIVE" for alert in result["alerts"])


def test_invalid_alert_status_is_rejected():
    with pytest.raises(ValueError, match="Invalid forecast alert status"):
        forecast_manager.get_forecast_alerts("INVALID")
