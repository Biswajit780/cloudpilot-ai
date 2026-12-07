from datetime import datetime, timezone
from math import isfinite
from statistics import mean


RESOURCE_CONFIG = {
    "cpu_usage": {
        "name": "CPU",
        "recommendation": (
            "Inspect high-CPU processes, review application workload, "
            "and consider scaling resources."
        ),
    },
    "memory_usage": {
        "name": "Memory",
        "recommendation": (
            "Identify memory-intensive processes, investigate possible "
            "memory leaks, and consider increasing RAM."
        ),
    },
    "disk_usage": {
        "name": "Disk",
        "recommendation": (
            "Identify large files and log growth, clean unnecessary data, "
            "and plan additional storage."
        ),
    },
}


def parse_timestamp(value):
    """Convert an ISO timestamp into a timezone-aware datetime."""

    if not value:
        return None

    try:
        timestamp = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)

        return timestamp.astimezone(timezone.utc)

    except (ValueError, TypeError, AttributeError):
        return None


def calculate_resource_risk(field, metrics):
    """Calculate resource risk using recent values and trends."""

    config = RESOURCE_CONFIG[field]

    samples = []

    for item in metrics:
        value = item.get(field)

        try:
            value = float(value)
        except (ValueError, TypeError):
            continue

        if not isfinite(value):
            continue

        samples.append(value)

    if len(samples) < 2:
        return None

    # Metrics are expected in newest-first order.
    latest = samples[0]
    recent = list(reversed(samples[:5]))

    average = mean(recent)
    trend = recent[-1] - recent[0]

    score = 0
    evidence = []

    # Current utilization risk.
    if latest >= 95:
        score += 55
        evidence.append("Current utilization is critically high.")
    elif latest >= 90:
        score += 45
        evidence.append("Current utilization is very high.")
    elif latest >= 85:
        score += 35
        evidence.append("Current utilization is high.")
    elif latest >= 75:
        score += 20
        evidence.append("Current utilization is elevated.")
    elif latest >= 65:
        score += 10
        evidence.append("Current utilization is approaching warning levels.")

    # Increasing utilization trend.
    if trend >= 20:
        score += 30
        evidence.append("Utilization increased sharply across recent samples.")
    elif trend >= 12:
        score += 20
        evidence.append("Utilization is increasing rapidly.")
    elif trend >= 6:
        score += 10
        evidence.append("Utilization has an increasing trend.")
    elif trend <= -6:
        evidence.append("Utilization is decreasing.")

    # Sustained high utilization.
    if average >= 85:
        score += 15
        evidence.append("Recent average utilization is very high.")
    elif average >= 75:
        score += 8
        evidence.append("Recent average utilization is elevated.")

    score = min(score, 100)

    if score >= 80:
        risk_level = "CRITICAL"
    elif score >= 60:
        risk_level = "HIGH"
    elif score >= 35:
        risk_level = "MEDIUM"
    else:
        risk_level = "LOW"

    return {
        "component": config["name"],
        "risk_score": score,
        "risk_level": risk_level,
        "current_value": round(latest, 2),
        "recent_average": round(average, 2),
        "trend_change": round(trend, 2),
        "samples_analyzed": len(recent),
        "evidence": evidence,
        "recommendation": config["recommendation"],
    }


def predict_server_incident(
    metrics,
    now=None,
    stale_after_seconds=300,
):
    """Predict potential resource incidents from historical metrics."""

    if now is None:
        now = datetime.now(timezone.utc)

    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)

    now = now.astimezone(timezone.utc)

    valid_metrics = []

    for item in metrics:
        timestamp = parse_timestamp(item.get("timestamp"))

        if timestamp is None:
            continue

        valid_metrics.append((timestamp, item))

    valid_metrics.sort(
        key=lambda item: item[0],
        reverse=True,
    )

    if not valid_metrics:
        return {
            "status": "INSUFFICIENT_DATA",
            "risk_score": None,
            "risk_level": "UNKNOWN",
            "message": "No valid historical metrics are available.",
            "predictions": [],
        }

    latest_timestamp, latest_metric = valid_metrics[0]

    metrics_age = max(
        0,
        (now - latest_timestamp).total_seconds(),
    )

    if metrics_age > stale_after_seconds:
        return {
            "status": "STALE_DATA",
            "risk_score": None,
            "risk_level": "UNKNOWN",
            "last_metric_timestamp": latest_timestamp.isoformat(),
            "metrics_age_seconds": round(metrics_age),
            "message": (
                "Historical metrics are too old for a reliable "
                "current resource-risk assessment."
            ),
            "predictions": [],
        }

    ordered_metrics = [
        item for _, item in valid_metrics
    ]

    if len(ordered_metrics) < 5:
        return {
            "status": "INSUFFICIENT_DATA",
            "risk_score": None,
            "risk_level": "UNKNOWN",
            "samples_available": len(ordered_metrics),
            "message": (
                "At least five recent metric samples are required "
                "for initial prediction."
            ),
            "predictions": [],
        }

    predictions = []

    for field in RESOURCE_CONFIG:
        prediction = calculate_resource_risk(
            field,
            ordered_metrics,
        )

        if prediction is not None:
            predictions.append(prediction)

    if not predictions:
        return {
            "status": "INSUFFICIENT_DATA",
            "risk_score": None,
            "risk_level": "UNKNOWN",
            "message": "No usable CPU, memory, or disk measurements found.",
            "predictions": [],
        }

    highest_risk = max(
        predictions,
        key=lambda item: item["risk_score"],
    )

    return {
        "status": "ANALYZED",
        "risk_score": highest_risk["risk_score"],
        "risk_level": highest_risk["risk_level"],
        "primary_risk": highest_risk["component"],
        "last_metric_timestamp": latest_timestamp.isoformat(),
        "metrics_age_seconds": round(metrics_age),
        "samples_analyzed": len(ordered_metrics),
        "predictions": predictions,
        "message": (
            "Predictions are based on recent resource utilization "
            "and observed trends. They indicate potential risk, "
            "not confirmed future failures."
        ),
    }
