from datetime import datetime, timezone, timedelta

import pytest

from src.api.server_manager import calculate_agent_health


@pytest.fixture
def current_time():
    return datetime(2026, 12, 20, 0, 0, 0, tzinfo=timezone.utc)


@pytest.mark.parametrize(
    ("age_seconds", "expected"),
    [
        (0, "ONLINE"),
        (10, "ONLINE"),
        (30, "ONLINE"),
        (31, "STALE"),
        (45, "STALE"),
        (60, "STALE"),
        (61, "OFFLINE"),
        (120, "OFFLINE"),
    ],
)
def test_calculate_agent_health_by_heartbeat_age(
    current_time, age_seconds, expected
):
    last_seen = (
        current_time - timedelta(seconds=age_seconds)
    ).isoformat()

    result = calculate_agent_health(last_seen, current_time)

    assert result["agent_health"] == expected
    assert result["heartbeat_age_seconds"] == age_seconds


@pytest.mark.parametrize("last_seen", [None, "", "invalid"])
def test_calculate_agent_health_handles_invalid_timestamp(last_seen):
    result = calculate_agent_health(last_seen)

    assert result == {
        "agent_health": "UNKNOWN",
        "heartbeat_age_seconds": None,
    }


def test_calculate_agent_health_handles_naive_timestamp(current_time):
    last_seen = (
        current_time - timedelta(seconds=45)
    ).replace(tzinfo=None).isoformat()

    result = calculate_agent_health(last_seen, current_time)

    assert result["agent_health"] == "STALE"
    assert result["heartbeat_age_seconds"] == 45


def test_calculate_agent_health_handles_future_timestamp(current_time):
    last_seen = (
        current_time + timedelta(seconds=30)
    ).isoformat()

    result = calculate_agent_health(last_seen, current_time)

    assert result["agent_health"] == "ONLINE"
    assert result["heartbeat_age_seconds"] == 0
