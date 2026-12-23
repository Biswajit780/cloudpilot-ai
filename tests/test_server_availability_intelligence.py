
from datetime import datetime, timezone

from src.api.server_availability_intelligence import (
    build_server_availability_intelligence,
)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def server(server_id, health, age=10):
    return {
        "server_id": server_id,
        "hostname": server_id,
        "status": "OFFLINE" if health == "OFFLINE" else "ONLINE",
        "agent_health": health,
        "heartbeat_age_seconds": age,
        "last_heartbeat": "2026-12-20T11:59:50+00:00",
    }


def test_availability_classifications_and_summary():
    result = build_server_availability_intelligence(
        [
            server("online", "ONLINE"),
            server("stale", "STALE", 45),
            server("offline", "OFFLINE", 100),
            server("unknown", "UNKNOWN", None),
        ],
        [],
        NOW,
    )

    assert result["summary"] == {
        "total": 4,
        "online": 1,
        "stale": 1,
        "offline": 1,
        "unknown": 1,
        "active_outages": 0,
        "servers_requiring_investigation": 3,
    }


def test_active_outage_duration_and_priority():
    incidents = [{
        "server_id": "offline",
        "component": "Availability",
        "status": "ACTIVE",
        "first_observed": "2026-12-20T11:00:00+00:00",
        "duration_seconds": 3600,
    }]

    result = build_server_availability_intelligence(
        [server("offline", "OFFLINE", 500)],
        incidents,
        NOW,
    )

    item = result["servers"][0]
    assert item["active_availability_incidents"] == 1
    assert item["active_outage_duration_seconds"] == 3600
    assert item["priority_level"] == "CRITICAL"
    assert result["summary"]["active_outages"] == 1


def test_recovery_duration_uses_recorded_incident_duration():
    incidents = [{
        "server_id": "online",
        "component": "Availability",
        "status": "RECOVERED",
        "first_observed": "2026-12-20T10:00:00+00:00",
        "resolved_at": "2026-12-20T10:30:00+00:00",
        "duration_seconds": 1800,
    }]

    result = build_server_availability_intelligence(
        [server("online", "ONLINE")],
        incidents,
        NOW,
    )

    recovery = result["recovery_intelligence"]
    assert recovery["recovered_outages"] == 1
    assert recovery["measurable_recoveries"] == 1
    assert recovery["average_recovery_seconds"] == 1800
    assert recovery["median_recovery_seconds"] == 1800


def test_repeated_recoveries_increase_investigation_priority():
    incidents = [
        {
            "server_id": "online",
            "component": "Availability",
            "status": "RECOVERED",
            "first_observed": "2026-12-19T10:00:00+00:00",
            "resolved_at": "2026-12-19T10:10:00+00:00",
            "duration_seconds": 600,
        },
        {
            "server_id": "online",
            "component": "Availability",
            "status": "RECOVERED",
            "first_observed": "2026-12-20T10:00:00+00:00",
            "resolved_at": "2026-12-20T10:10:00+00:00",
            "duration_seconds": 600,
        },
    ]

    result = build_server_availability_intelligence(
        [server("online", "ONLINE")],
        incidents,
        NOW,
    )

    item = result["servers"][0]
    assert item["recovered_availability_incidents"] == 2
    assert item["investigation_priority"] == 5
    assert item["priority_level"] == "ELEVATED"


def test_missing_recovery_timestamps_are_not_counted_as_measurable():
    incidents = [{
        "server_id": "online",
        "component": "Availability",
        "status": "RECOVERED",
        "first_observed": None,
        "resolved_at": None,
        "duration_seconds": None,
    }]

    result = build_server_availability_intelligence(
        [server("online", "ONLINE")],
        incidents,
        NOW,
    )

    recovery = result["recovery_intelligence"]
    assert recovery["recovered_outages"] == 1
    assert recovery["measurable_recoveries"] == 0
    assert recovery["average_recovery_seconds"] is None
