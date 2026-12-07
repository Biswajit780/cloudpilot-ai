from datetime import datetime, timedelta, timezone

from src.agent.incident_forecaster import (
    calculate_resource_forecast,
    forecast_server_resources,
    parse_timestamp,
)


NOW = datetime(2026, 12, 7, 12, 0, tzinfo=timezone.utc)


def make_metrics(values, interval_minutes=1):
    """Create predictable historical resource metrics."""
    return [
        {
            "timestamp": (
                NOW - timedelta(
                    minutes=(len(values) - index - 1) * interval_minutes
                )
            ).isoformat(),
            "cpu_usage": value,
            "memory_usage": value,
            "disk_usage": value,
        }
        for index, value in enumerate(values)
    ]


def test_parse_timestamp_normalizes_utc():
    result = parse_timestamp("2026-12-07T12:00:00Z")

    assert result == NOW


def test_normal_resource_usage():
    metrics = make_metrics([40, 40, 41, 40, 40])

    result = calculate_resource_forecast(
        metrics, "CPU", now=NOW
    )

    assert result["status"] == "NORMAL"
    assert result["current_value"] == 40
    assert result["estimated_minutes"] is None


def test_rising_resource_usage_predicts_exhaustion():
    metrics = make_metrics([75, 77, 79, 81, 83])

    result = calculate_resource_forecast(
        metrics, "CPU", now=NOW
    )

    assert result["status"] == "APPROACHING_CRITICAL"
    assert result["slope_per_minute"] == 2.0
    assert result["estimated_minutes"] == 6.0


def test_warning_threshold():
    metrics = make_metrics([88, 89, 90, 91, 92])

    result = calculate_resource_forecast(
        metrics, "Memory", now=NOW
    )

    assert result["status"] == "WARNING"
    assert result["current_value"] == 92


def test_critical_threshold():
    metrics = make_metrics([92, 93, 94, 95, 96])

    result = calculate_resource_forecast(
        metrics, "Disk", now=NOW
    )

    assert result["status"] == "CRITICAL"
    assert result["current_value"] == 96


def test_insufficient_metrics():
    metrics = make_metrics([40, 41, 42])

    result = calculate_resource_forecast(
        metrics, "CPU", now=NOW
    )

    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["confidence"] == "LOW"


def test_stale_metrics():
    old_time = NOW - timedelta(minutes=10)

    metrics = [
        {
            "timestamp": (
                old_time - timedelta(minutes=4 - index)
            ).isoformat(),
            "cpu_usage": 50 + index,
        }
        for index in range(5)
    ]

    result = calculate_resource_forecast(
        metrics, "CPU", now=NOW
    )

    assert result["status"] == "STALE_DATA"
    assert result["confidence"] == "NONE"


def test_invalid_metric_values_are_ignored():
    metrics = [
        {
            "timestamp": NOW.isoformat(),
            "cpu_usage": 150,
        },
        {
            "timestamp": "invalid-timestamp",
            "cpu_usage": 50,
        },
        {
            "timestamp": NOW.isoformat(),
            "cpu_usage": None,
        },
    ]

    result = calculate_resource_forecast(
        metrics, "CPU", now=NOW
    )

    assert result["status"] == "INSUFFICIENT_DATA"
    assert result["current_value"] is None


def test_server_forecast_calculates_aggregate_risk():
    metrics = make_metrics([75, 77, 79, 81, 83])

    result = forecast_server_resources(metrics, now=NOW)

    assert result["status"] == "ANALYZED"
    assert result["risk_score"] == 85
    assert result["risk_level"] == "HIGH"
    assert result["primary_risk"] == "memory"
    assert set(result["resources"]) == {"cpu", "memory", "disk"}
