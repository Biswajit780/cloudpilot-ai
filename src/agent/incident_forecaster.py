"""Explainable, trend-based resource exhaustion forecasting."""

from datetime import datetime, timezone
from statistics import mean
import math


RESOURCE_CONFIG = {
    "CPU": {
        "field": "cpu_usage",
        "warning": 90.0,
        "critical": 95.0,
    },
    "Memory": {
        "field": "memory_usage",
        "warning": 90.0,
        "critical": 95.0,
    },
    "Disk": {
        "field": "disk_usage",
        "warning": 90.0,
        "critical": 95.0,
    },
}

MIN_SAMPLES = 5
MAX_SAMPLES = 20
STALE_AFTER_SECONDS = 300
FORECAST_WINDOW_MINUTES = 60


def parse_timestamp(value):
    """Parse an ISO timestamp and normalize it to UTC."""

    if not value:
        return None

    try:
        parsed = datetime.fromisoformat(
            str(value).replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed.astimezone(timezone.utc)

    except (TypeError, ValueError):
        return None


def calculate_resource_forecast(
    metrics,
    component,
    now=None,
    stale_after_seconds=STALE_AFTER_SECONDS,
):
    """Estimate time to critical utilization using recent metric trends."""

    config = RESOURCE_CONFIG[component]
    field = config["field"]
    critical = config["critical"]

    now = now or datetime.now(timezone.utc)

    samples = []

    for metric in metrics:
        timestamp = parse_timestamp(metric.get("timestamp"))

        try:
            value = float(metric.get(field))
        except (TypeError, ValueError):
            continue

        if timestamp is None or not math.isfinite(value):
            continue

        if not 0 <= value <= 100:
            continue

        samples.append((timestamp, value))

    samples.sort(key=lambda item: item[0])

    if not samples:
        return {
            "status": "INSUFFICIENT_DATA",
            "component": component,
            "current_value": None,
            "slope_per_minute": None,
            "estimated_minutes": None,
            "confidence": "NONE",
        }

    latest_time, latest_value = samples[-1]
    age_seconds = max(0, (now - latest_time).total_seconds())

    if age_seconds > stale_after_seconds:
        return {
            "status": "STALE_DATA",
            "component": component,
            "current_value": round(latest_value, 2),
            "slope_per_minute": None,
            "estimated_minutes": None,
            "confidence": "NONE",
            "metrics_age_seconds": round(age_seconds, 1),
        }

    samples = samples[-MAX_SAMPLES:]

    if len(samples) < MIN_SAMPLES:
        return {
            "status": "INSUFFICIENT_DATA",
            "component": component,
            "current_value": round(latest_value, 2),
            "slope_per_minute": None,
            "estimated_minutes": None,
            "confidence": "LOW",
            "samples_analyzed": len(samples),
        }

    # Convert timestamps into minutes from the first sample.
    start_time = samples[0][0]
    x_values = [
        (timestamp - start_time).total_seconds() / 60
        for timestamp, _ in samples
    ]
    y_values = [value for _, value in samples]

    x_mean = mean(x_values)
    y_mean = mean(y_values)

    denominator = sum((x - x_mean) ** 2 for x in x_values)

    if denominator <= 0:
        slope = 0.0
    else:
        slope = sum(
            (x - x_mean) * (y - y_mean)
            for x, y in zip(x_values, y_values)
        ) / denominator

    slope = round(slope, 4)

    estimated_minutes = None

    if slope > 0 and latest_value < critical:
        estimated_minutes = round(
            (critical - latest_value) / slope,
            2,
        )

    # Estimate trend consistency from consecutive changes.
    increases = sum(
        1 for previous, current in zip(y_values, y_values[1:])
        if current > previous
    )

    trend_consistency = increases / max(1, len(y_values) - 1)
    duration_minutes = x_values[-1] - x_values[0]

    if len(samples) >= 12 and duration_minutes >= 2 and trend_consistency >= 0.65:
        confidence = "HIGH"
    elif len(samples) >= 8 and duration_minutes >= 1:
        confidence = "MEDIUM"
    else:
        confidence = "LOW"

    if latest_value >= critical:
        status = "CRITICAL"
    elif latest_value >= config["warning"]:
        status = "WARNING"
    elif (
        estimated_minutes is not None
        and estimated_minutes <= FORECAST_WINDOW_MINUTES
    ):
        status = "APPROACHING_CRITICAL"
    else:
        status = "NORMAL"

    return {
        "status": status,
        "component": component,
        "current_value": round(latest_value, 2),
        "critical_threshold": critical,
        "slope_per_minute": slope,
        "estimated_minutes": estimated_minutes,
        "confidence": confidence,
        "samples_analyzed": len(samples),
        "trend_consistency": round(trend_consistency, 2),
        "metrics_age_seconds": round(age_seconds, 1),
    }


def forecast_server_resources(metrics, now=None):
    """Forecast CPU, memory, and disk exhaustion for one server."""

    forecasts = {}

    for component in RESOURCE_CONFIG:
        forecasts[component.lower()] = calculate_resource_forecast(
            metrics,
            component,
            now=now,
        )

    scored_resources = []

    for component, forecast in forecasts.items():
        status = forecast["status"]
        eta = forecast.get("estimated_minutes")

        if status == "CRITICAL":
            score = 100
        elif status == "WARNING":
            score = 85
        elif status == "APPROACHING_CRITICAL":
            if eta is not None and eta <= 5:
                score = 95
            elif eta is not None and eta <= 15:
                score = 85
            elif eta is not None and eta <= 30:
                score = 75
            else:
                score = 60
        elif status == "NORMAL":
            value = forecast.get("current_value") or 0
            score = min(50, round(value * 0.5))
        else:
            score = 0

        forecast["risk_score"] = score
        scored_resources.append((score, component))

    risk_score, primary_risk = max(scored_resources)

    if risk_score >= 90:
        risk_level = "CRITICAL"
    elif risk_score >= 70:
        risk_level = "HIGH"
    elif risk_score >= 40:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    return {
        "status": "ANALYZED",
        "generated_at": (
            now or datetime.now(timezone.utc)
        ).isoformat(),
        "risk_score": risk_score,
        "risk_level": risk_level,
        "primary_risk": primary_risk,
        "resources": forecasts,
    }
