import json
from datetime import datetime
from types import SimpleNamespace

import pytest

from src.agent import collector


def test_collect_metrics_returns_valid_values(monkeypatch):
    monkeypatch.setattr(collector.psutil, "cpu_percent", lambda interval: 25.5)
    monkeypatch.setattr(
        collector.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(percent=40.0, available=2 * 1024 * 1024),
    )
    monkeypatch.setattr(
        collector.psutil,
        "disk_usage",
        lambda path: SimpleNamespace(percent=30.0),
    )

    metrics = collector.collect_metrics()

    assert metrics["cpu_usage"] == 25.5
    assert metrics["memory_usage"] == 40.0
    assert metrics["available_memory_mb"] == 2.0
    assert metrics["disk_usage"] == 30.0
    assert isinstance(datetime.fromisoformat(metrics["timestamp"]), datetime)


@pytest.mark.parametrize(
    ("function_name", "arguments"),
    [
        ("cpu_percent", {"interval": 1}),
        ("virtual_memory", {}),
        ("disk_usage", {"/": None}),
    ],
)
def test_collect_metrics_propagates_collection_errors(
    monkeypatch, function_name, arguments
):
    def fail(*args, **kwargs):
        raise OSError("Simulated collection failure")

    monkeypatch.setattr(collector.psutil, function_name, fail)

    with pytest.raises(OSError, match="Simulated collection failure"):
        collector.collect_metrics()


def test_check_alerts_preserves_existing_thresholds():
    metrics = {
        "cpu_usage": 81,
        "memory_usage": 86,
        "disk_usage": 91,
    }

    alerts = collector.check_alerts(metrics)

    assert alerts == [
        "HIGH CPU UTILIZATION",
        "HIGH MEMORY UTILIZATION",
        "LOW DISK CAPACITY",
    ]


def test_check_alerts_returns_empty_for_healthy_metrics():
    metrics = {
        "cpu_usage": 20,
        "memory_usage": 40,
        "disk_usage": 50,
    }

    assert collector.check_alerts(metrics) == []
