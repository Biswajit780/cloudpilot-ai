from datetime import datetime, timezone

from src.api import container_monitor
from src.api import observability_manager as observability


def test_request_summary_exposes_error_fields_and_history():
    with observability._lock:
        observability._requests.clear()

    try:
        observability.record_request("GET", "/ok", 200, 10)
        observability.record_request("GET", "/bad", 404, 20)
        observability.record_request("GET", "/error", 500, 30)

        result = observability.get_request_summary()

        assert result["requests"] == 3
        assert result["client_errors"] == 1
        assert result["server_errors"] == 1
        assert result["errors_4xx"] == 1
        assert result["errors_5xx"] == 1
        assert result["client_error_rate_percent"] == 33.33
        assert result["server_error_rate_percent"] == 33.33
        assert len(result["history"]) == 61
        assert sum(bucket["requests"] for bucket in result["history"]) == 3
    finally:
        with observability._lock:
            observability._requests.clear()


def test_empty_request_summary_has_zero_rates():
    with observability._lock:
        observability._requests.clear()

    result = observability.get_request_summary()

    assert result["requests"] == 0
    assert result["client_error_rate_percent"] == 0
    assert result["server_error_rate_percent"] == 0
    assert len(result["history"]) == 61


def test_container_metrics_normalize_docker_percentages():
    container_monitor.update_container_metrics({
        "available": True,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "container_count": 1,
        "containers": [{
            "name": "cloudpilot-api",
            "cpu_percent": "0.25%",
            "memory_percent": "12.50%",
            "restart_count": "3",
        }],
    })

    result = container_monitor.get_container_metrics()
    container = result["containers"][0]

    assert result["status"] == "HEALTHY"
    assert container["cpu_percent"] == 0.25
    assert container["memory_percent"] == 12.5
    assert container["restart_count"] == 3


def test_container_metrics_handle_invalid_values():
    container_monitor.update_container_metrics({
        "available": True,
        "collected_at": datetime.now(timezone.utc).isoformat(),
        "container_count": 1,
        "containers": [{
            "cpu_percent": "unknown",
            "memory_percent": None,
            "restart_count": "invalid",
        }],
    })

    container = container_monitor.get_container_metrics()["containers"][0]

    assert container["cpu_percent"] is None
    assert container["memory_percent"] is None
    assert container["restart_count"] is None
