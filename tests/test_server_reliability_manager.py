
from datetime import datetime, timezone

import pytest

from src.api.server_reliability_manager import (
    build_server_reliability_intelligence,
)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def make_server(server_id="node-a", registered="2026-11-20T12:00:00+00:00"):
    return {
        "server_id": server_id,
        "hostname": server_id,
        "registered_at": registered,
        "agent_health": "ONLINE",
        "last_heartbeat": "2026-12-20T11:59:50+00:00",
    }


def incident(
    server_id="node-a",
    status="RECOVERED",
    start="2026-12-19T10:00:00+00:00",
    resolved="2026-12-19T11:00:00+00:00",
):
    return {
        "incident_id": f"{server_id}-{start}",
        "server_id": server_id,
        "component": "Availability",
        "status": status,
        "first_observed": start,
        "resolved_at": resolved,
        "severity": "CRITICAL",
        "duration_seconds": 3600,
    }


def test_windows_are_returned_and_sla_is_not_verifiable():
    result = build_server_reliability_intelligence(
        [make_server()],
        [],
        sla_target=99.9,
        now=NOW,
    )

    item = result["servers"][0]
    assert set(item["availability_windows"]) == {"7d", "30d", "90d"}
    assert item["availability_windows"]["7d"]["recorded_availability_percent"] == 100
    assert item["availability_windows"]["7d"]["sla_assessment"] == "NOT_VERIFIABLE"
    assert result["summary"]["sla_verifiable_servers"] == 0


def test_recorded_outage_reduces_incident_derived_availability():
    result = build_server_reliability_intelligence(
        [make_server()],
        [incident()],
        sla_target=99.9,
        now=NOW,
    )

    metrics = result["servers"][0]["availability_windows"]["7d"]
    assert metrics["recorded_downtime_seconds"] == 3600
    assert metrics["outage_count"] == 1
    assert metrics["recorded_availability_percent"] < 100
    assert metrics["estimate_meets_target"] is False
    assert metrics["sla_assessment"] == "NOT_VERIFIABLE"


def test_overlapping_incidents_do_not_double_count_downtime():
    incidents = [
        incident(start="2026-12-19T10:00:00+00:00",
                 resolved="2026-12-19T11:00:00+00:00"),
        incident(start="2026-12-19T10:30:00+00:00",
                 resolved="2026-12-19T11:30:00+00:00"),
    ]

    result = build_server_reliability_intelligence(
        [make_server()],
        incidents,
        now=NOW,
    )

    metrics = result["servers"][0]["availability_windows"]["7d"]
    assert metrics["recorded_downtime_seconds"] == 5400
    assert metrics["outage_count"] == 2


def test_active_incident_counts_until_now():
    incidents = [
        incident(
            status="ACTIVE",
            start="2026-12-20T11:00:00+00:00",
            resolved=None,
        )
    ]

    result = build_server_reliability_intelligence(
        [make_server()],
        incidents,
        now=NOW,
    )

    metrics = result["servers"][0]["availability_windows"]["7d"]
    assert metrics["recorded_downtime_seconds"] == 3600
    assert metrics["outage_count"] == 1


def test_registration_time_missing_means_no_availability_estimate():
    result = build_server_reliability_intelligence(
        [make_server(registered=None)],
        [],
        now=NOW,
    )

    metrics = result["servers"][0]["availability_windows"]["30d"]
    assert metrics["recorded_availability_percent"] is None
    assert metrics["evidence_status"] == "REGISTRATION_TIME_UNAVAILABLE"


def test_sla_target_validation():
    with pytest.raises(ValueError):
        build_server_reliability_intelligence(
            [make_server()],
            [],
            sla_target=85,
            now=NOW,
        )


def test_non_availability_incidents_are_ignored():
    cpu_incident = incident()
    cpu_incident["component"] = "CPU"

    result = build_server_reliability_intelligence(
        [make_server()],
        [cpu_incident],
        now=NOW,
    )

    metrics = result["servers"][0]["availability_windows"]["7d"]
    assert metrics["recorded_downtime_seconds"] == 0
    assert result["summary"]["recorded_availability_incidents"] == 0
