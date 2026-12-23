import sqlite3
from datetime import datetime, timedelta, timezone

import pytest

from src.api import database, backup_manager, retention_manager


@pytest.fixture
def retention_db(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    backup_dir = data_dir / "backups"
    db_file = data_dir / "cloudpilot.db"
    data_dir.mkdir()

    monkeypatch.setattr(database, "DB_FILE", db_file)
    monkeypatch.setattr(database, "DATA_DIR", data_dir)

    monkeypatch.setattr(backup_manager, "DB_FILE", db_file)
    monkeypatch.setattr(backup_manager, "DATA_DIR", data_dir)
    monkeypatch.setattr(backup_manager, "BACKUP_DIR", backup_dir)

    now = datetime.now(timezone.utc)
    old = (now - timedelta(days=120)).isoformat()
    recent = (now - timedelta(days=1)).isoformat()

    with sqlite3.connect(db_file) as conn:
        conn.executescript("""
            CREATE TABLE server_metrics (
                metric_id INTEGER PRIMARY KEY,
                timestamp TEXT
            );

            CREATE TABLE server_network_traffic (
                traffic_id INTEGER PRIMARY KEY,
                timestamp TEXT
            );

            CREATE TABLE server_network_diagnostics (
                diagnostic_id INTEGER PRIMARY KEY,
                checked_at TEXT
            );

            CREATE TABLE forecast_snapshots (
                snapshot_id INTEGER PRIMARY KEY,
                timestamp TEXT
            );

            CREATE TABLE forecast_alerts (
                alert_id INTEGER PRIMARY KEY,
                status TEXT,
                resolved_at TEXT,
                updated_at TEXT,
                created_at TEXT
            );

            CREATE TABLE server_incidents (
                incident_id INTEGER PRIMARY KEY
            );

            CREATE TABLE server_incident_events (
                event_id INTEGER PRIMARY KEY,
                incident_id INTEGER
            );

            CREATE TABLE servers (
                server_id INTEGER PRIMARY KEY
            );
        """)

        for table in (
            "server_metrics",
            "server_network_traffic",
            "server_network_diagnostics",
            "forecast_snapshots",
        ):
            column = (
                "checked_at"
                if table == "server_network_diagnostics"
                else "timestamp"
            )
            conn.execute(
                f"INSERT INTO {table} ({column}) VALUES (?)",
                (old,),
            )
            conn.execute(
                f"INSERT INTO {table} ({column}) VALUES (?)",
                (recent,),
            )

        conn.execute(
            """INSERT INTO forecast_alerts
               (status, resolved_at, updated_at, created_at)
               VALUES ('RESOLVED', ?, ?, ?)""",
            (old, old, old),
        )

        conn.execute(
            """INSERT INTO forecast_alerts
               (status, resolved_at, updated_at, created_at)
               VALUES ('ACTIVE', NULL, ?, ?)""",
            (recent, recent),
        )

        conn.execute(
            """INSERT INTO forecast_alerts
               (status, resolved_at, updated_at, created_at)
               VALUES ('RESOLVED', ?, ?, ?)""",
            (recent, recent, recent),
        )

        conn.execute("INSERT INTO server_incidents DEFAULT VALUES")
        conn.execute(
            "INSERT INTO server_incident_events (incident_id) VALUES (1)"
        )
        conn.execute("INSERT INTO servers DEFAULT VALUES")

    return db_file


def test_preview_identifies_five_eligible_records(retention_db):
    result = retention_manager.preview_retention()

    assert result["dry_run"] is True
    assert result["total_eligible"] == 5
    assert result["deleted_records"] == 0


def test_default_run_does_not_delete_records(retention_db):
    result = retention_manager.run_retention()

    assert result["dry_run"] is True
    assert result["total_eligible"] == 5

    with sqlite3.connect(retention_db) as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM server_metrics"
        ).fetchone()[0] == 2


def test_cleanup_creates_backup_and_preserves_protected_data(retention_db):
    result = retention_manager.run_retention(dry_run=False)

    assert result["backup_verified"] is True
    assert result["total_deleted"] == 5

    with sqlite3.connect(retention_db) as conn:
        for table in (
            "server_metrics",
            "server_network_traffic",
            "server_network_diagnostics",
            "forecast_snapshots",
        ):
            assert conn.execute(
                f"SELECT COUNT(*) FROM {table}"
            ).fetchone()[0] == 1

        assert conn.execute(
            "SELECT COUNT(*) FROM forecast_alerts"
        ).fetchone()[0] == 2

        assert conn.execute(
            "SELECT COUNT(*) FROM server_incidents"
        ).fetchone()[0] == 1

        assert conn.execute(
            "SELECT COUNT(*) FROM server_incident_events"
        ).fetchone()[0] == 1

        assert conn.execute(
            "SELECT COUNT(*) FROM servers"
        ).fetchone()[0] == 1


def test_retention_does_not_delete_when_backup_creation_fails(
    retention_db,
    monkeypatch,
):
    def fail_backup():
        raise OSError("Simulated backup failure")

    monkeypatch.setattr(
        retention_manager,
        "create_backup",
        fail_backup,
    )

    with pytest.raises(OSError, match="Simulated backup failure"):
        retention_manager.run_retention(dry_run=False)

    with sqlite3.connect(retention_db) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM server_metrics"
        ).fetchone()[0] == 2


def test_retention_does_not_delete_when_backup_verification_fails(
    retention_db,
    monkeypatch,
):
    monkeypatch.setattr(
        retention_manager,
        "create_backup",
        lambda: {
            "backup_path": "test-backup.sqlite3",
            "valid": True,
        },
    )

    monkeypatch.setattr(
        retention_manager,
        "verify_database",
        lambda path: {
            "integrity": "corrupt",
            "foreign_key_violations": 0,
            "valid": False,
        },
    )

    with pytest.raises(
        RuntimeError,
        match="Retention backup verification failed",
    ):
        retention_manager.run_retention(dry_run=False)

    with sqlite3.connect(retention_db) as connection:
        assert connection.execute(
            "SELECT COUNT(*) FROM server_metrics"
        ).fetchone()[0] == 2
