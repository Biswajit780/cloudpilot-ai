"""In-memory container telemetry received from trusted host agents."""

import math
import threading
from datetime import datetime, timezone

_lock = threading.Lock()
_snapshot = None


def _number(value):
    """Convert Docker percentage strings to finite numeric values."""
    if value is None:
        return None
    try:
        result = float(str(value).strip().removesuffix("%"))
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def _integer(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def update_container_metrics(data):
    global _snapshot

    if not isinstance(data, dict):
        return

    with _lock:
        _snapshot = data.copy()


def get_container_metrics():
    with _lock:
        data = _snapshot.copy() if _snapshot else None

    if not data:
        return {
            "status": "UNKNOWN",
            "available": False,
            "container_count": 0,
            "containers": [],
            "collected_at": None,
            "age_seconds": None,
        }

    age_seconds = None

    try:
        timestamp = datetime.fromisoformat(
            data["collected_at"].replace("Z", "+00:00")
        )
        age_seconds = max(
            0,
            int((datetime.now(timezone.utc) - timestamp).total_seconds()),
        )
    except (KeyError, TypeError, ValueError):
        pass

    available = (
        data.get("available") is True
        and age_seconds is not None
        and age_seconds <= 90
    )

    containers = []
    for original in data.get("containers", []):
        if not isinstance(original, dict):
            continue
        container = original.copy()
        container["cpu_percent"] = _number(
            container.get("cpu_percent")
        )
        container["memory_percent"] = _number(
            container.get("memory_percent")
        )
        container["restart_count"] = _integer(
            container.get("restart_count")
        )
        containers.append(container)

    return {
        **data,
        "containers": containers,
        "available": available,
        "status": "HEALTHY" if available else "STALE",
        "age_seconds": age_seconds,
    }
