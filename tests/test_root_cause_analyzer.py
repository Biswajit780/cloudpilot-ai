import sqlite3
from contextlib import nullcontext
from unittest.mock import patch

from src.agent.root_cause_analyzer import (
    collect_network_diagnostic_assessment,
    generate_root_cause_analysis,
)


def make_database():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute("""
        CREATE TABLE server_network_diagnostics (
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
            dns_resolved_addresses_json TEXT NOT NULL DEFAULT '[]'
        )
    """)
    return connection


def insert_sample(connection, checked_at, packet_loss=None, latency=None):
    connection.execute("""
        INSERT INTO server_network_diagnostics (
            server_id, checked_at, gateway, gateway_status,
            gateway_latency_ms, gateway_packet_loss_percent,
            dns_status, dns_hostname, dns_resolution_time_ms,
            dns_resolved_addresses_json
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        "server-1", checked_at, "192.168.1.1", "HEALTHY",
        latency, packet_loss, "HEALTHY", "example.com", 10.0, "[]",
    ))


def make_incident(component="Network Packet Loss", threshold=20.0):
    return {
        "incident_id": "incident-1",
        "server_id": "server-1",
        "component": component,
        "severity": "HIGH",
        "status": "ACTIVE",
        "message": "Network diagnostic incident",
        "first_observed": "2026-12-01T10:00:00+00:00",
        "last_observed": "2026-12-01T10:05:00+00:00",
        "threshold_value": threshold,
    }


def assess(connection, incident):
    with patch(
        "src.agent.root_cause_analyzer.get_connection",
        return_value=nullcontext(connection),
    ):
        return collect_network_diagnostic_assessment(incident)


def test_old_incident_sample_survives_250_newer_samples():
    connection = make_database()

    insert_sample(
        connection, "2026-12-01T10:02:00+00:00", packet_loss=35.0
    )

    # Insert 250 later records, all inside the diagnostic evidence window.
    # The old LIMIT 200 query would discard the original incident sample.
    for index in range(250):
        seconds = 6 * 60 + index
        minute, second = divmod(seconds, 60)
        timestamp = f"2026-12-01T10:{minute:02d}:{second:02d}+00:00"
        insert_sample(connection, timestamp, packet_loss=0.0)

    result = assess(connection, make_incident())

    assert result["status"] == "UNHEALTHY"
    assert result["sample_count"] == 1
    assert result["context_sample_count"] == 250
    assert result["latest_value"] == 35.0


def test_packet_loss_respects_recorded_threshold_50():
    connection = make_database()
    insert_sample(
        connection, "2026-12-01T10:02:00+00:00", packet_loss=30.0
    )

    result = assess(connection, make_incident(threshold=50.0))

    assert result["status"] == "HEALTHY"
    assert result["threshold_value"] == 50.0


def test_packet_loss_respects_recorded_threshold_20():
    connection = make_database()
    insert_sample(
        connection, "2026-12-01T10:02:00+00:00", packet_loss=30.0
    )

    result = assess(connection, make_incident(threshold=20.0))

    assert result["status"] == "UNHEALTHY"
    assert result["threshold_value"] == 20.0


def test_latency_respects_recorded_threshold_250():
    connection = make_database()
    insert_sample(
        connection, "2026-12-01T10:02:00+00:00", latency=150.0
    )

    result = assess(
        connection,
        make_incident("Network Latency", threshold=250.0),
    )

    assert result["status"] == "HEALTHY"
    assert result["threshold_value"] == 250.0


def test_latency_respects_recorded_threshold_100():
    connection = make_database()
    insert_sample(
        connection, "2026-12-01T10:02:00+00:00", latency=150.0
    )

    result = assess(
        connection,
        make_incident("Network Latency", threshold=100.0),
    )

    assert result["status"] == "UNHEALTHY"
    assert result["threshold_value"] == 100.0


def test_missing_packet_loss_returns_insufficient_data():
    connection = make_database()
    insert_sample(connection, "2026-12-01T10:02:00+00:00")

    result = assess(connection, make_incident())

    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["latest_value"] is None


def test_invalid_packet_loss_returns_insufficient_data():
    connection = make_database()
    insert_sample(
        connection, "2026-12-01T10:02:00+00:00", packet_loss=150.0
    )

    result = assess(connection, make_incident())

    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["latest_value"] is None


def test_context_only_sample_cannot_confirm_incident_condition():
    connection = make_database()
    insert_sample(
        connection, "2026-12-01T09:50:00+00:00", packet_loss=80.0
    )

    result = assess(connection, make_incident())

    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["sample_count"] == 0
    assert result["context_sample_count"] == 1
    assert result["sample_context"] == "CONTEXT_ONLY"


def test_network_rca_formats_limitations_with_real_line_breaks():
    evidence = {
        "incident": {
            "incident_id": "incident-1",
            "server_id": "server-1",
            "component": "Network Packet Loss",
            "severity": "HIGH",
            "status": "ACTIVE",
        },
        "network_diagnostic_assessment": {
            "component": "Network Packet Loss",
            "status": "INSUFFICIENT_DATA",
            "sample_count": 0,
            "latest_value": None,
            "threshold_value": None,
            "finding": "No packet-loss measurement is available.",
            "evidence_limitations": [
                "First limitation.",
                "Second limitation.",
            ],
        },
    }

    result = generate_root_cause_analysis(evidence)

    assert result["status"] == "completed"
    assert "- First limitation.\n- Second limitation." in result["analysis"]
    assert r"\n" not in result["analysis"]
