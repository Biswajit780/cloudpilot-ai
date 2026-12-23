import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta

import pytest

from src.api import container_observability_manager as manager


@pytest.fixture
def container_db(monkeypatch):
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row

    connection.execute("""
        CREATE TABLE container_metrics_history (
            metric_id INTEGER PRIMARY KEY AUTOINCREMENT,
            server_id TEXT NOT NULL,
            container_id TEXT NOT NULL,
            container_name TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            state TEXT,
            health TEXT,
            cpu_percent REAL,
            memory_percent REAL,
            network_rx_bytes INTEGER,
            network_tx_bytes INTEGER,
            network_rx_bytes_per_sec REAL,
            network_tx_bytes_per_sec REAL
        )
    """)

    @contextmanager
    def fake_connection():
        yield connection

    monkeypatch.setattr(manager, "get_connection", fake_connection)
    yield connection
    connection.close()


def insert_sample(
    connection,
    container_id,
    timestamp,
    name="cloudpilot-api",
    cpu=10,
    memory=20,
    state="running",
    health="healthy",
):
    connection.execute("""
        INSERT INTO container_metrics_history (
            server_id, container_id, container_name, timestamp,
            state, health, cpu_percent, memory_percent
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        "server-1", container_id, name, timestamp,
        state, health, cpu, memory,
    ))


def test_live_snapshots_exclude_stale_instances(container_db):
    now = datetime.now(timezone.utc)

    insert_sample(
        container_db,
        "old-container-id",
        (now - timedelta(minutes=10)).isoformat(),
    )
    insert_sample(
        container_db,
        "current-container-id",
        now.isoformat(),
    )

    container_db.commit()

    result = manager.get_latest_container_snapshots()

    assert result["available"] is True
    assert result["status"] == "HEALTHY"
    assert result["container_count"] == 1
    assert result["stale_container_count"] == 1
    assert result["containers"][0]["container_id"] == (
        "current-container-id"
    )


def test_live_snapshots_reject_future_samples(container_db):
    future = datetime.now(timezone.utc) + timedelta(minutes=5)

    insert_sample(
        container_db,
        "future-container-id",
        future.isoformat(),
    )
    container_db.commit()

    result = manager.get_latest_container_snapshots()

    assert result["available"] is False
    assert result["status"] == "UNKNOWN"
    assert result["container_count"] == 0
    assert result["stale_container_count"] == 1


def test_forecast_combines_recreated_container_instances(container_db):
    now = datetime.now(timezone.utc)

    # Three samples from the previous Docker instance.
    for index in range(3):
        timestamp = now - timedelta(minutes=6 - index)
        insert_sample(
            container_db,
            "old-container-id",
            timestamp.isoformat(),
            cpu=10 + index * 10,
            memory=20 + index * 10,
        )

    # Three later samples from the replacement instance.
    for index in range(3):
        timestamp = now - timedelta(minutes=3 - index)
        insert_sample(
            container_db,
            "new-container-id",
            timestamp.isoformat(),
            cpu=40 + index * 10,
            memory=50 + index * 10,
        )

    container_db.commit()

    result = manager.get_container_forecasts()

    assert result["count"] == 1

    forecast = result["forecasts"][0]
    assert forecast["container_name"] == "cloudpilot-api"
    assert forecast["container_id"] == "new-container-id"
    assert forecast["sample_count"] == 6
    assert forecast["valid_sample_count"] == 6
    assert forecast["instance_count"] == 2
    assert set(forecast["instance_ids"]) == {
        "old-container-id",
        "new-container-id",
    }
    assert forecast["forecast_status"] == "TREND_DETECTED"
    assert forecast["cpu_hours_to_90"] is not None
    assert forecast["memory_hours_to_90"] is not None


def test_forecasts_remain_separate_between_servers(container_db):
    now = datetime.now(timezone.utc)

    for index in range(5):
        timestamp = (now - timedelta(minutes=5 - index)).isoformat()
        insert_sample(
            container_db,
            "container-a",
            timestamp,
            cpu=10 + index,
        )
        container_db.execute("""
            INSERT INTO container_metrics_history (
                server_id, container_id, container_name, timestamp,
                state, health, cpu_percent, memory_percent
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            "server-2", "container-b", "cloudpilot-api",
            timestamp, "running", "healthy", 20 + index, 30 + index,
        ))

    container_db.commit()

    result = manager.get_container_forecasts()

    assert result["count"] == 2
    assert {item["server_id"] for item in result["forecasts"]} == {
        "server-1", "server-2",
    }
