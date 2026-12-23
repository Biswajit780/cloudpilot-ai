from datetime import datetime, timedelta, timezone
from statistics import mean
import math


RESOURCE_FIELDS = {
    "cpu": "cpu_usage",
    "memory": "memory_usage",
    "disk": "disk_usage",
}

WARNING_THRESHOLD = 80.0
CRITICAL_THRESHOLD = 90.0
MIN_FORECAST_SAMPLES = 6
MIN_FORECAST_SPAN_SECONDS = 3600


def _parse_time(value):
    if not value:
        return None
    try:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)
        return result.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def _number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) and 0 <= result <= 100 else None
    except (TypeError, ValueError, OverflowError):
        return None


def _resource_forecast(history, field):
    points = []
    for row in history:
        timestamp = _parse_time(row.get("timestamp"))
        value = _number(row.get(field))
        if timestamp and value is not None:
            points.append((timestamp.timestamp(), value))

    if len(points) < MIN_FORECAST_SAMPLES:
        return {
            "status": "INSUFFICIENT_DATA",
            "trend_direction": "INSUFFICIENT_DATA",
            "sample_count": len(points),
            "hours_to_critical": None,
            "trend_per_hour": None,
            "r_squared": None,
            "confidence": "LOW",
            "message": "At least six valid samples are required.",
        }

    points.sort()
    elapsed = points[-1][0] - points[0][0]

    if elapsed < MIN_FORECAST_SPAN_SECONDS:
        return {
            "status": "INSUFFICIENT_DATA",
            "trend_direction": "INSUFFICIENT_DATA",
            "sample_count": len(points),
            "hours_to_critical": None,
            "trend_per_hour": None,
            "r_squared": None,
            "confidence": "LOW",
            "message": "Samples must span at least one hour.",
        }

    x_mean = mean(point[0] for point in points)
    y_mean = mean(point[1] for point in points)
    denominator = sum((point[0] - x_mean) ** 2 for point in points)

    if denominator <= 0:
        slope = 0.0
    else:
        slope = sum(
            (x - x_mean) * (y - y_mean)
            for x, y in points
        ) / denominator

    per_hour = slope * 3600
    current = points[-1][1]

    predicted = [
        y_mean + slope * (x - x_mean)
        for x, _ in points
    ]
    total_variation = sum((y - y_mean) ** 2 for _, y in points)
    residual = sum(
        (actual - estimate) ** 2
        for (_, actual), estimate in zip(points, predicted)
    )
    r_squared = (
        max(0.0, min(1.0, 1 - residual / total_variation))
        if total_variation > 0 else 0.0
    )

    if len(points) >= 12 and r_squared >= 0.80:
        confidence = "HIGH"
    elif len(points) >= 8 and r_squared >= 0.50:
        confidence = "MODERATE"
    else:
        confidence = "LOW"

    if per_hour > 0.25:
        trend_direction = "RISING"
    elif per_hour < -0.25:
        trend_direction = "FALLING"
    else:
        trend_direction = "STABLE"

    if current >= CRITICAL_THRESHOLD:
        status = "AT_OR_ABOVE_CRITICAL"
        hours = 0.0
    elif trend_direction != "RISING":
        status = "NO_UPWARD_TREND"
        hours = None
    elif r_squared < 0.50:
        status = "UNRELIABLE_TREND"
        hours = None
    else:
        hours = (CRITICAL_THRESHOLD - current) / per_hour
        status = "PROJECTED_CRITICAL" if hours <= 720 else "LONG_RANGE_ESTIMATE"

    return {
        "status": status,
        "trend_direction": trend_direction,
        "sample_count": len(points),
        "hours_to_critical": round(hours, 2) if hours is not None else None,
        "trend_per_hour": round(per_hour, 4),
        "r_squared": round(r_squared, 4),
        "confidence": confidence,
        "message": (
            "Linear trend estimate, not a guaranteed exhaustion date."
            if status in ("PROJECTED_CRITICAL", "LONG_RANGE_ESTIMATE")
            else "Trend fit is too weak for a reliable time-to-critical estimate."
            if status == "UNRELIABLE_TREND"
            else "Observed resource usage is at or above the critical threshold."
            if status == "AT_OR_ABOVE_CRITICAL"
            else "No meaningful upward trend is currently detected."
        ),
    }


def _resource_summary(history, field):
    values = [
        value for row in history
        if (value := _number(row.get(field))) is not None
    ]

    latest_value = _number(history[-1].get(field)) if history else None

    return {
        "current": round(latest_value, 2) if latest_value is not None else None,
        "average": round(mean(values), 2) if values else None,
        "maximum": round(max(values), 2) if values else None,
        "sample_count": len(values),
        "forecast": _resource_forecast(history, field),
    }


def build_fleet_capacity_intelligence(servers, metrics_by_server, now=None):
    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)
    current_time = current_time.astimezone(timezone.utc)

    results = []
    all_resource_values = {key: [] for key in RESOURCE_FIELDS}
    fresh_resource_values = {key: [] for key in RESOURCE_FIELDS}
    risks = []
    underutilized = []
    investigation_queue = []

    for server in servers:
        server_id = server.get("server_id")
        history = sorted(
            metrics_by_server.get(server_id, []),
            key=lambda row: _parse_time(row.get("timestamp"))
            or datetime.min.replace(tzinfo=timezone.utc),
        )

        resources = {
            name: _resource_summary(history, field)
            for name, field in RESOURCE_FIELDS.items()
        }

        pressure = []
        for name, data in resources.items():
            value = data["current"]
            if value is None:
                continue
            all_resource_values[name].append(value)

            if value >= CRITICAL_THRESHOLD:
                pressure.append({
                    "resource": name,
                    "value": value,
                    "severity": "CRITICAL",
                })
            elif value >= WARNING_THRESHOLD:
                pressure.append({
                    "resource": name,
                    "value": value,
                    "severity": "WARNING",
                })

        known = [data["current"] for data in resources.values()
                 if data["current"] is not None]

        if not history or not known:
            health = "UNKNOWN"
        elif any(item["severity"] == "CRITICAL" for item in pressure):
            health = "CRITICAL"
        elif pressure:
            health = "DEGRADED"
        elif any(data["current"] is None for data in resources.values()):
            health = "PARTIAL"
        else:
            health = "HEALTHY"

        sample_times = [
            _parse_time(row.get("timestamp"))
            for row in history
            if _parse_time(row.get("timestamp"))
        ]
        span_seconds = (
            (max(sample_times) - min(sample_times)).total_seconds()
            if len(sample_times) >= 2 else 0
        )

        latest_timestamp = max(sample_times) if sample_times else None
        metric_age_seconds = (
            max(0, round((current_time - latest_timestamp).total_seconds()))
            if latest_timestamp else None
        )

        metric_freshness = (
            "NO_METRICS" if metric_age_seconds is None
            else "FRESH" if metric_age_seconds <= 90
            else "STALE"
        )

        if metric_freshness == "FRESH":
            for name, data in resources.items():
                if data["current"] is not None:
                    fresh_resource_values[name].append(data["current"])

        historical_warning_samples = 0
        historical_critical_samples = 0

        for row in history:
            values = [
                _number(row.get(field))
                for field in RESOURCE_FIELDS.values()
            ]
            values = [value for value in values if value is not None]

            if any(value >= CRITICAL_THRESHOLD for value in values):
                historical_critical_samples += 1
            elif any(value >= WARNING_THRESHOLD for value in values):
                historical_warning_samples += 1

        averages = {
            key: data["average"] for key, data in resources.items()
        }

        is_underutilized = (
            len(history) >= MIN_FORECAST_SAMPLES
            and span_seconds >= MIN_FORECAST_SPAN_SECONDS
            and averages["cpu"] is not None
            and averages["memory"] is not None
            and averages["disk"] is not None
            and averages["cpu"] < 20
            and averages["memory"] < 35
            and averages["disk"] < 50
        )

        item = {
            "server_id": server_id,
            "hostname": server.get("hostname") or server_id,
            "agent_health": str(
                server.get("agent_health") or "UNKNOWN"
            ).upper(),
            "metric_freshness": metric_freshness,
            "metric_age_seconds": metric_age_seconds,
            "latest_metric_timestamp": (
                latest_timestamp.isoformat() if latest_timestamp else None
            ),
            "historical_warning_samples": historical_warning_samples,
            "historical_critical_samples": historical_critical_samples,
            "resources": resources,
            "health": health,
            "historical_resource_health": health,
            "current_health": (
                "UNKNOWN" if health == "UNKNOWN"
                else "STALE" if metric_freshness == "STALE"
                else health
            ),
            "pressure": pressure,
            "sample_count": len(history),
            "history_span_seconds": round(span_seconds),
            "underutilization_candidate": is_underutilized,
            "history": [
                {
                    "timestamp": row.get("timestamp"),
                    "cpu": _number(row.get("cpu_usage")),
                    "memory": _number(row.get("memory_usage")),
                    "disk": _number(row.get("disk_usage")),
                }
                for row in history[-100:]
            ],
        }

        priority_score = 0
        priority_reasons = []

        if item["agent_health"] == "OFFLINE":
            priority_score += 50
            priority_reasons.append("Agent is offline")
        elif item["agent_health"] == "STALE":
            priority_score += 30
            priority_reasons.append("Agent heartbeat is stale")

        if metric_freshness == "STALE":
            priority_score += 20
            priority_reasons.append("Resource metrics are stale")
        elif metric_freshness == "NO_METRICS":
            priority_score += 25
            priority_reasons.append("No resource metrics are available")

        if health == "CRITICAL":
            priority_score += 25
            priority_reasons.append("Recorded resource pressure is critical")
        elif health == "DEGRADED":
            priority_score += 15
            priority_reasons.append("Recorded resource pressure is elevated")

        priority_score = min(100, priority_score)
        priority_level = (
            "CRITICAL" if priority_score >= 75
            else "HIGH" if priority_score >= 50
            else "MEDIUM" if priority_score >= 25
            else "LOW"
        )

        item["investigation_priority_score"] = priority_score
        item["investigation_priority"] = priority_level
        item["investigation_reasons"] = priority_reasons

        if priority_score > 0:
            investigation_queue.append({
                "server_id": server_id,
                "hostname": item["hostname"],
                "priority_score": priority_score,
                "priority": priority_level,
                "agent_health": item["agent_health"],
                "metric_freshness": metric_freshness,
                "metric_age_seconds": metric_age_seconds,
                "current_health": item["current_health"],
                "reasons": priority_reasons,
            })

        results.append(item)

        # Only fresh measurements qualify as current capacity risks.
        if pressure and metric_freshness == "FRESH":
            risks.append({
                "server_id": server_id,
                "hostname": item["hostname"],
                "health": health,
                "pressure": pressure,
            })

        if is_underutilized:
            underutilized.append({
                "server_id": server_id,
                "hostname": item["hostname"],
                "average_cpu": averages["cpu"],
                "average_memory": averages["memory"],
                "average_disk": averages["disk"],
                "sample_count": len(history),
                "recommendation": "Review workload and capacity allocation.",
            })

    known_values = [
        value
        for values in all_resource_values.values()
        for value in values
    ]

    fleet_health_score = (
        round(100 - mean(known_values), 1) if known_values else None
    )

    fresh_known_values = [
        value
        for values in fresh_resource_values.values()
        for value in values
    ]
    current_resource_health_score = (
        round(100 - mean(fresh_known_values), 1)
        if fresh_known_values else None
    )

    current_resource_averages = {
        key: round(mean(values), 2) if values else None
        for key, values in fresh_resource_values.items()
    }

    summary = {
        "server_count": len(results),
        "healthy": sum(item["health"] == "HEALTHY" for item in results),
        "degraded": sum(item["health"] == "DEGRADED" for item in results),
        "critical": sum(item["health"] == "CRITICAL" for item in results),
        "unknown": sum(item["health"] == "UNKNOWN" for item in results),
        "partial": sum(item["health"] == "PARTIAL" for item in results),
        "servers_with_resource_risk": len(risks),
        "underutilization_candidates": len(underutilized),
        "fleet_health_score": fleet_health_score,
        "resource_averages": {
            key: round(mean(values), 2) if values else None
            for key, values in all_resource_values.items()
        },
        "known_resource_observations": len(known_values),
    }

    agent_states = [item["agent_health"] for item in results]
    online = agent_states.count("ONLINE")
    stale = agent_states.count("STALE")
    offline = agent_states.count("OFFLINE")
    unknown_agents = agent_states.count("UNKNOWN")

    known_agents = online + stale + offline
    availability_score = (
        round((online + stale * 0.5) / known_agents * 100, 1)
        if known_agents else None
    )

    resource_score = current_resource_health_score

    if resource_score is not None and availability_score is not None:
        combined_score = round(
            resource_score * 0.70 + availability_score * 0.30, 1
        )
    else:
        combined_score = (
            resource_score if resource_score is not None
            else availability_score
        )

    current_critical = any(
        item["current_health"] == "CRITICAL" for item in results
    )
    has_stale_current_data = any(
        item["current_health"] == "STALE" for item in results
    )
    has_partial_current_data = any(
        item["current_health"] == "PARTIAL" for item in results
    )

    if current_critical:
        fleet_status = "CRITICAL"
    elif offline or stale or has_stale_current_data or has_partial_current_data:
        fleet_status = "DEGRADED"
    elif combined_score is None:
        fleet_status = "UNKNOWN"
    else:
        fleet_status = "HEALTHY"

    summary.update({
        "online_agents": online,
        "stale_agents": stale,
        "offline_agents": offline,
        "unknown_agents": unknown_agents,
        "availability_score": availability_score,
        "combined_fleet_health_score": combined_score,
        "current_resource_health_score": current_resource_health_score,
        "current_resource_averages": current_resource_averages,
        "fresh_resource_observations": len(fresh_known_values),
        "servers_requiring_investigation": len(investigation_queue),
        "fleet_status": fleet_status,
        "fresh_metrics": sum(
            item["metric_freshness"] == "FRESH" for item in results
        ),
        "stale_metrics": sum(
            item["metric_freshness"] == "STALE" for item in results
        ),
        "servers_without_metrics": sum(
            item["metric_freshness"] == "NO_METRICS" for item in results
        ),
        "historical_warning_samples": sum(
            item["historical_warning_samples"] for item in results
        ),
        "historical_critical_samples": sum(
            item["historical_critical_samples"] for item in results
        ),
    })

    investigation_queue.sort(
        key=lambda item: (
            item["priority_score"],
            item["metric_age_seconds"] or 0,
        ),
        reverse=True,
    )

    response = {
        "generated_at": current_time.isoformat(),
        "summary": summary,
        "servers": results,
        "investigation_queue": investigation_queue,
        "capacity_risks": risks,
        "underutilization_candidates": underutilized,
        "methodology": {
            "health": (
                "Historical resource health uses the latest recorded sample. "
                "Current health is UNKNOWN without metrics, STALE when the "
                "latest metrics are older than 90 seconds, and otherwise "
                "reflects current resource pressure."
            ),
            "warning_threshold_percent": WARNING_THRESHOLD,
            "critical_threshold_percent": CRITICAL_THRESHOLD,
            "forecast": (
                "Linear regression over recorded samples. At least six valid "
                "samples spanning one hour are required. Forecasts are estimates."
            ),
            "underutilization": (
                "Candidate requires at least six samples spanning one hour "
                "and average CPU below 20%, memory below 35%, disk below 50%."
            ),
            "limitations": [
                "Missing metrics are excluded, not treated as zero.",
                "Offline servers may have stale resource metrics.",
                "Historical resource health is not proof of current health.",
                "Current fleet resource score uses fresh metrics only.",
                "Forecast ETAs are suppressed when regression fit R² is below 0.50.",
                "Forecasts do not account for workload changes or scheduled jobs.",
                "Underutilization is not an instruction to remove or resize servers.",
            ],
        },
    }
    response["capacity_v4"] = _build_capacity_intelligence_v4(
        results, summary, current_time
    )
    response["capacity_v5"] = _build_capacity_intelligence_v5(
        results, summary, current_time
    )
    return response


def _build_capacity_intelligence_v4(results, summary, current_time):
    """
    Fleet demand and capacity intelligence.

    Only fresh server measurements contribute to current fleet projections.
    Forecast-derived warnings require a usable regression fit.
    """

    growth_trends = []
    historical_growth_trends = []
    exhaustion_warnings = []
    recommendations = []
    prioritized_risks = []

    eligible_growth = {
        key: [] for key in RESOURCE_FIELDS
    }

    for server in results:
        server_id = server["server_id"]
        hostname = server["hostname"]
        fresh = server["metric_freshness"] == "FRESH"
        current_health = server["current_health"]

        server_risks = []
        server_recommendations = []

        for resource_name, resource in server["resources"].items():
            forecast = resource.get("forecast") or {}
            current = resource.get("current")
            direction = forecast.get("trend_direction", "INSUFFICIENT_DATA")
            r_squared = forecast.get("r_squared")
            trend_per_hour = forecast.get("trend_per_hour")
            confidence = forecast.get("confidence", "LOW")

            reliable = (
                fresh
                and current is not None
                and direction == "RISING"
                and r_squared is not None
                and r_squared >= 0.50
                and trend_per_hour is not None
                and trend_per_hour > 0
            )

            projected_24h = None
            projected_7d = None

            if reliable:
                projected_24h = round(
                    min(100.0, current + trend_per_hour * 24), 2
                )
                projected_7d = round(
                    min(100.0, current + trend_per_hour * 168), 2
                )
                eligible_growth[resource_name].append(trend_per_hour)

            trend_item = {
                "server_id": server_id,
                "hostname": hostname,
                "resource": resource_name,
                "current": current,
                "trend_direction": direction,
                "trend_per_hour": trend_per_hour,
                "projected_24h": projected_24h,
                "projected_7d": projected_7d,
                "confidence": confidence,
                "r_squared": r_squared,
                "forecast_status": forecast.get("status"),
                "metric_freshness": server["metric_freshness"],
            }

            if current is not None:
                if fresh:
                    growth_trends.append(trend_item)
                else:
                    historical_growth_trends.append(trend_item)

            severity = None
            reason = None
            hours_to_critical = forecast.get("hours_to_critical")

            if fresh and current is not None and current >= CRITICAL_THRESHOLD:
                severity = "CRITICAL"
                reason = "Current fresh measurement is at or above the critical threshold."
            elif fresh and current is not None and current >= WARNING_THRESHOLD:
                severity = "WARNING"
                reason = "Current fresh measurement is at or above the warning threshold."
            elif (
                reliable
                and hours_to_critical is not None
                and 0 <= hours_to_critical <= 168
            ):
                severity = "FORECAST"
                reason = "Reliable upward trend projects critical resource pressure within seven days."

            if severity:
                warning = {
                    "server_id": server_id,
                    "hostname": hostname,
                    "resource": resource_name,
                    "current": current,
                    "severity": severity,
                    "reason": reason,
                    "hours_to_critical": hours_to_critical,
                    "projected_24h": projected_24h,
                    "projected_7d": projected_7d,
                    "confidence": confidence,
                    "r_squared": r_squared,
                    "evidence": (
                        "CURRENT_MEASUREMENT"
                        if severity in ("CRITICAL", "WARNING")
                        else "RELIABLE_TREND_ESTIMATE"
                    ),
                }
                exhaustion_warnings.append(warning)
                server_risks.append(warning)

            if severity == "CRITICAL":
                server_recommendations.append({
                    "server_id": server_id,
                    "hostname": hostname,
                    "resource": resource_name,
                    "priority": "CRITICAL",
                    "action": "Investigate current resource saturation immediately.",
                    "reason": reason,
                    "evidence": "CURRENT_MEASUREMENT",
                })
            elif severity == "WARNING":
                server_recommendations.append({
                    "server_id": server_id,
                    "hostname": hostname,
                    "resource": resource_name,
                    "priority": "HIGH",
                    "action": "Review workload and available capacity before further growth.",
                    "reason": reason,
                    "evidence": "CURRENT_MEASUREMENT",
                })
            elif severity == "FORECAST":
                server_recommendations.append({
                    "server_id": server_id,
                    "hostname": hostname,
                    "resource": resource_name,
                    "priority": "MEDIUM",
                    "action": "Plan capacity review and monitor the rising resource trend.",
                    "reason": reason,
                    "evidence": "RELIABLE_TREND_ESTIMATE",
                })
            elif reliable:
                server_recommendations.append({
                    "server_id": server_id,
                    "hostname": hostname,
                    "resource": resource_name,
                    "priority": "LOW",
                    "action": "Continue monitoring the sustained upward resource trend.",
                    "reason": "A reliable upward trend exists but critical pressure is not projected within seven days.",
                    "evidence": "RELIABLE_TREND_ESTIMATE",
                })

        if not fresh:
            server_recommendations.append({
                "server_id": server_id,
                "hostname": hostname,
                "resource": None,
                "priority": "HIGH" if server["metric_freshness"] == "STALE" else "MEDIUM",
                "action": "Restore telemetry before making capacity decisions.",
                "reason": "Current resource demand cannot be verified from fresh metrics.",
                "evidence": "TELEMETRY_FRESHNESS",
            })

        recommendations.extend(server_recommendations)

        if server_risks or not fresh:
            risk_score = (
                100 if any(x["severity"] == "CRITICAL" for x in server_risks)
                else 80 if any(x["severity"] == "WARNING" for x in server_risks)
                else 65 if any(x["severity"] == "FORECAST" for x in server_risks)
                else 45
            )
            if not fresh and not server_risks:
                risk_score = 45

            prioritized_risks.append({
                "server_id": server_id,
                "hostname": hostname,
                "risk_score": risk_score,
                "risk_level": (
                    "CRITICAL" if risk_score >= 90
                    else "HIGH" if risk_score >= 70
                    else "MEDIUM" if risk_score >= 40
                    else "LOW"
                ),
                "current_health": current_health,
                "metric_freshness": server["metric_freshness"],
                "risk_count": len(server_risks),
                "reasons": [
                    item["reason"] for item in server_risks
                ] or (
                    ["Current resource telemetry is unavailable or stale."]
                    if not fresh else []
                ),
            })

    growth_trends.sort(
        key=lambda item: (
            item["resource"],
            item["trend_per_hour"] or 0,
        ),
        reverse=True,
    )
    historical_growth_trends.sort(
        key=lambda item: (
            item["resource"],
            item["trend_per_hour"] or 0,
        ),
        reverse=True,
    )

    severity_order = {"CRITICAL": 0, "WARNING": 1, "FORECAST": 2}
    exhaustion_warnings.sort(
        key=lambda item: (
            severity_order.get(item["severity"], 9),
            item["hours_to_critical"]
            if item["hours_to_critical"] is not None else 999999,
        )
    )

    priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    recommendations.sort(
        key=lambda item: (
            priority_order.get(item["priority"], 9),
            item["hostname"],
            item["resource"] or "",
        )
    )
    prioritized_risks.sort(
        key=lambda item: item["risk_score"],
        reverse=True,
    )

    fleet_demand = {}

    for resource_name in RESOURCE_FIELDS:
        rates = eligible_growth[resource_name]
        average_rate = round(mean(rates), 4) if rates else None
        current_average = summary.get(
            "current_resource_averages", {}
        ).get(resource_name)

        fleet_demand[resource_name] = {
            "current_average": current_average,
            "average_growth_per_hour": average_rate,
            "projected_average_24h": (
                round(min(100.0, current_average + average_rate * 24), 2)
                if current_average is not None and average_rate is not None
                else None
            ),
            "projected_average_7d": (
                round(min(100.0, current_average + average_rate * 168), 2)
                if current_average is not None and average_rate is not None
                else None
            ),
            "contributing_servers": len(rates),
            "trend_quality": (
                "ESTIMATED_FROM_RELIABLE_SERVER_TRENDS"
                if rates else "INSUFFICIENT_RELIABLE_TRENDS"
            ),
        }

    return {
        "generated_at": current_time.isoformat(),
        "fleet_demand": fleet_demand,
        "growth_trends": growth_trends,
        "historical_growth_trends": historical_growth_trends,
        "exhaustion_warnings": exhaustion_warnings,
        "recommendations": recommendations,
        "prioritized_risks": prioritized_risks,
        "summary": {
            "growth_trends": len(growth_trends),
            "historical_growth_trends": len(historical_growth_trends),
            "exhaustion_warnings": len(exhaustion_warnings),
            "critical_warnings": sum(
                item["severity"] == "CRITICAL"
                for item in exhaustion_warnings
            ),
            "forecast_warnings": sum(
                item["severity"] == "FORECAST"
                for item in exhaustion_warnings
            ),
            "recommendations": len(recommendations),
            "servers_prioritized": len(prioritized_risks),
        },
        "methodology": {
            "fleet_projection": (
                "Fleet average projections use the average growth rate of "
                "servers with fresh metrics and reliable upward regression trends. "
                "They are directional estimates, not workload-aware forecasts."
            ),
            "exhaustion": (
                "Current warnings require fresh measurements. Forecast warnings "
                "require fresh metrics, rising trend direction, R² >= 0.50, "
                "and estimated time to critical within seven days."
            ),
            "recommendations": (
                "Recommendations are evidence-based investigation prompts, "
                "not automated scaling or resizing actions."
            ),
            "limitations": [
                "Stale and missing metrics do not contribute to current demand projections.",
                "Fleet projections average eligible server growth rates; they are not total infrastructure capacity models.",
                "No CPU core, RAM capacity, disk free-byte or workload reservation data is assumed.",
                "No automated cloud scaling or infrastructure changes are performed.",
                "Forecasts may change when workloads, traffic or scheduled jobs change.",
            ],
        },
    }



def _build_capacity_intelligence_v5(results, summary, current_time):
    """Build 30-day projections and utilisation headroom from fresh metrics."""

    headroom = []
    server_forecasts = []
    recommendations = []
    fleet_forecasts = {}

    horizons = {
        "24h": 24,
        "7d": 168,
        "30d": 720,
    }

    for server in results:
        if server["metric_freshness"] != "FRESH":
            continue

        hostname = server["hostname"]
        server_id = server["server_id"]

        for resource_name, resource in server["resources"].items():
            current = resource.get("current")
            if current is None:
                continue

            headroom.append({
                "server_id": server_id,
                "hostname": hostname,
                "resource": resource_name,
                "current": current,
                "remaining_to_warning": round(
                    max(0.0, WARNING_THRESHOLD - current), 2
                ),
                "remaining_to_critical": round(
                    max(0.0, CRITICAL_THRESHOLD - current), 2
                ),
                "remaining_to_full": round(max(0.0, 100.0 - current), 2),
                "measurement": "UTILISATION_PERCENTAGE_POINTS",
            })

            forecast = resource.get("forecast") or {}
            slope = forecast.get("trend_per_hour")
            r_squared = forecast.get("r_squared")
            sample_count = forecast.get("sample_count", 0)

            reliable = (
                isinstance(slope, (int, float))
                and isinstance(r_squared, (int, float))
                and r_squared >= 0.50
                and sample_count >= MIN_FORECAST_SAMPLES
                and forecast.get("trend_direction") == "RISING"
                and forecast.get("status") not in (
                    "INSUFFICIENT_DATA",
                    "UNRELIABLE_TREND",
                    "NO_UPWARD_TREND",
                )
            )

            projections = {}
            for label, hours in horizons.items():
                projections[label] = (
                    round(max(0.0, min(100.0, current + slope * hours)), 2)
                    if reliable else None
                )

            item = {
                "server_id": server_id,
                "hostname": hostname,
                "resource": resource_name,
                "current": current,
                "trend_direction": forecast.get("trend_direction"),
                "trend_per_hour": slope,
                "r_squared": r_squared,
                "confidence": forecast.get("confidence", "LOW"),
                "sample_count": sample_count,
                "reliable": reliable,
                "projections": projections,
                "projection_status": (
                    "ESTIMATED" if reliable else "INSUFFICIENT_CONFIDENCE"
                ),
            }
            server_forecasts.append(item)

            projected_30d = projections["30d"]

            if current >= CRITICAL_THRESHOLD:
                recommendations.append({
                    "server_id": server_id,
                    "hostname": hostname,
                    "resource": resource_name,
                    "priority": "CRITICAL",
                    "action": "Investigate current resource saturation and assess scaling options.",
                    "reason": "Fresh utilisation is at or above the critical threshold.",
                    "evidence": "CURRENT_MEASUREMENT",
                })
            elif current >= WARNING_THRESHOLD:
                recommendations.append({
                    "server_id": server_id,
                    "hostname": hostname,
                    "resource": resource_name,
                    "priority": "HIGH",
                    "action": "Review workload demand and plan additional capacity.",
                    "reason": "Fresh utilisation has reached the warning threshold.",
                    "evidence": "CURRENT_MEASUREMENT",
                })
            elif (
                reliable
                and projected_30d is not None
                and projected_30d >= CRITICAL_THRESHOLD
            ):
                recommendations.append({
                    "server_id": server_id,
                    "hostname": hostname,
                    "resource": resource_name,
                    "priority": "MEDIUM",
                    "action": "Review scale-up or scale-out options before projected pressure.",
                    "reason": "A reliable linear trend estimates critical utilisation within 30 days.",
                    "evidence": "30_DAY_TREND_ESTIMATE",
                })

        if server.get("underutilization_candidate"):
            recommendations.append({
                "server_id": server_id,
                "hostname": hostname,
                "resource": None,
                "priority": "LOW",
                "action": "Review workload consolidation and allocated capacity.",
                "reason": "Sustained low average utilisation meets existing underutilisation criteria.",
                "evidence": "HISTORICAL_UTILISATION",
            })

    # Fleet projections average only fresh servers with usable regression fits.
    for resource_name in RESOURCE_FIELDS:
        matching = [
            item for item in server_forecasts
            if item["resource"] == resource_name and item["reliable"]
        ]

        fleet_forecasts[resource_name] = {
            "current_average": summary.get(
                "current_resource_averages", {}
            ).get(resource_name),
            "projected_average_24h": (
                round(sum(x["projections"]["24h"] for x in matching) / len(matching), 2)
                if matching else None
            ),
            "projected_average_7d": (
                round(sum(x["projections"]["7d"] for x in matching) / len(matching), 2)
                if matching else None
            ),
            "projected_average_30d": (
                round(sum(x["projections"]["30d"] for x in matching) / len(matching), 2)
                if matching else None
            ),
            "contributing_servers": len(matching),
            "status": "ESTIMATED" if matching else "INSUFFICIENT_RELIABLE_TRENDS",
        }

    priority_order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    recommendations.sort(
        key=lambda item: (
            priority_order.get(item["priority"], 9),
            item["hostname"],
            item["resource"] or "",
        )
    )

    return {
        "generated_at": current_time.isoformat(),
        "fleet_forecasts": fleet_forecasts,
        "server_forecasts": server_forecasts,
        "headroom": headroom,
        "recommendations": recommendations,
        "summary": {
            "servers_with_headroom": len({
                item["server_id"] for item in headroom
            }),
            "server_resource_forecasts": len(server_forecasts),
            "reliable_forecasts": sum(
                item["reliable"] for item in server_forecasts
            ),
            "recommendations": len(recommendations),
        },
        "methodology": {
            "projection": (
                "Linear trend projections over 24 hours, 7 days and 30 days. "
                "At least six valid samples and R² >= 0.50 are required. "
                "Long-range estimates are directional, not guaranteed outcomes."
            ),
            "headroom": (
                "Headroom is expressed in utilisation percentage points relative "
                "to warning, critical and full-utilisation thresholds. It is not "
                "a measurement of spare CPU cores, RAM GB or disk GB."
            ),
            "scaling": (
                "Scale-up and scale-out are review recommendations only. "
                "No infrastructure changes are performed automatically."
            ),
            "cost": (
                "Cloud cost estimates are unavailable until provider, instance "
                "size, region and pricing data are connected."
            ),
            "limitations": [
                "Stale and missing metrics are excluded from current projections.",
                "30-day linear estimates are sensitive to workload changes.",
                "Utilisation percentages do not reveal provisioned hardware capacity.",
                "No cloud provider pricing is assumed.",
                "Forecast accuracy requires future observations near each target time.",
            ],
        },
    }


def _update_capacity_forecast_accuracy(connection, capacity_v5, current_time):
    """Persist hourly forecast samples and evaluate matured predictions."""

    connection.execute("""
        CREATE TABLE IF NOT EXISTS capacity_forecast_evaluations (
            evaluation_id INTEGER PRIMARY KEY AUTOINCREMENT,
            server_id TEXT NOT NULL,
            resource TEXT NOT NULL,
            horizon_hours INTEGER NOT NULL,
            forecast_at TEXT NOT NULL,
            target_at TEXT NOT NULL,
            predicted_value REAL NOT NULL,
            actual_value REAL,
            evaluated_at TEXT,
            evaluation_status TEXT NOT NULL DEFAULT 'PENDING',
            UNIQUE(server_id, resource, horizon_hours, forecast_at)
        )
    """)

    tolerances = {
        24: 2,
        168: 12,
        720: 24,
    }

    pending = connection.execute("""
        SELECT evaluation_id, server_id, resource, horizon_hours,
               target_at, predicted_value
        FROM capacity_forecast_evaluations
        WHERE evaluation_status = 'PENDING'
          AND target_at <= ?
    """, (current_time.isoformat(),)).fetchall()

    for row in pending:
        item = dict(row)
        target = _parse_time(item["target_at"])
        if target is None:
            continue

        tolerance = tolerances[item["horizon_hours"]]
        start = (target - timedelta(hours=tolerance)).isoformat()
        end = (target + timedelta(hours=tolerance)).isoformat()

        field = RESOURCE_FIELDS.get(item["resource"])
        if not field:
            continue

        actual_row = connection.execute(f"""
            SELECT timestamp, {field} AS actual
            FROM server_metrics
            WHERE server_id = ?
              AND timestamp BETWEEN ? AND ?
              AND {field} IS NOT NULL
              AND {field} >= 0
              AND {field} <= 100
            ORDER BY ABS(
                julianday(timestamp) - julianday(?)
            ) ASC
            LIMIT 1
        """, (item["server_id"], start, end, target.isoformat())).fetchone()

        if actual_row and actual_row["actual"] is not None:
            connection.execute("""
                UPDATE capacity_forecast_evaluations
                SET actual_value = ?,
                    evaluated_at = ?,
                    evaluation_status = 'EVALUATED'
                WHERE evaluation_id = ?
            """, (
                float(actual_row["actual"]),
                current_time.isoformat(),
                item["evaluation_id"],
            ))
        elif current_time > target + timedelta(hours=tolerance):
            connection.execute("""
                UPDATE capacity_forecast_evaluations
                SET evaluated_at = ?,
                    evaluation_status = 'NO_MATCHING_OBSERVATION'
                WHERE evaluation_id = ?
            """, (current_time.isoformat(), item["evaluation_id"]))

    # Record at most one forecast per server/resource/horizon per hour.
    for item in capacity_v5["server_forecasts"]:
        if not item["reliable"]:
            continue

        for label, hours in (("24h", 24), ("7d", 168), ("30d", 720)):
            predicted = item["projections"].get(label)
            if predicted is None:
                continue

            cutoff = (current_time - timedelta(hours=1)).isoformat()
            exists = connection.execute("""
                SELECT 1
                FROM capacity_forecast_evaluations
                WHERE server_id = ?
                  AND resource = ?
                  AND horizon_hours = ?
                  AND forecast_at >= ?
                LIMIT 1
            """, (
                item["server_id"], item["resource"], hours, cutoff
            )).fetchone()

            if exists:
                continue

            target = current_time + timedelta(hours=hours)
            connection.execute("""
                INSERT OR IGNORE INTO capacity_forecast_evaluations (
                    server_id, resource, horizon_hours,
                    forecast_at, target_at, predicted_value
                )
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                item["server_id"],
                item["resource"],
                hours,
                current_time.isoformat(),
                target.isoformat(),
                predicted,
            ))

    accuracy_rows = connection.execute("""
        SELECT horizon_hours,
               COUNT(*) AS evaluated_count,
               ROUND(AVG(ABS(actual_value - predicted_value)), 2) AS mae
        FROM capacity_forecast_evaluations
        WHERE evaluation_status = 'EVALUATED'
        GROUP BY horizon_hours
        ORDER BY horizon_hours
    """).fetchall()

    pending_count = connection.execute("""
        SELECT COUNT(*) AS count
        FROM capacity_forecast_evaluations
        WHERE evaluation_status = 'PENDING'
    """).fetchone()["count"]

    accuracy = {
        "status": "AVAILABLE" if accuracy_rows else (
            "PENDING" if pending_count else "NO_FORECASTS"
        ),
        "pending_forecasts": pending_count,
        "evaluated_forecasts": [
            {
                "horizon_hours": row["horizon_hours"],
                "evaluated_count": row["evaluated_count"],
                "mean_absolute_error_percentage_points": row["mae"],
            }
            for row in accuracy_rows
        ],
        "method": (
            "Mean absolute error between a stored prediction and the nearest "
            "recorded metric within the horizon-specific evaluation window."
        ),
        "limitations": (
            "Accuracy is unavailable until target dates mature and matching "
            "observations are collected. Missing observations are not scored."
        ),
    }
    return accuracy



def get_fleet_capacity_intelligence():
    from src.api.database import get_connection
    from src.api.server_manager import get_servers

    servers = get_servers()
    metrics_by_server = {}

    with get_connection() as connection:
        rows = connection.execute("""
            SELECT server_id, timestamp, cpu_usage, memory_usage,
                   available_memory_mb, disk_usage
            FROM (
                SELECT server_id, timestamp, cpu_usage, memory_usage,
                       available_memory_mb, disk_usage,
                       ROW_NUMBER() OVER (
                           PARTITION BY server_id
                           ORDER BY timestamp DESC, metric_id DESC
                       ) AS row_number
                FROM server_metrics
            )
            WHERE row_number <= 500
            ORDER BY server_id, timestamp ASC
        """).fetchall()

    for row in rows:
        item = dict(row)
        metrics_by_server.setdefault(item["server_id"], []).append(item)

    result = build_fleet_capacity_intelligence(servers, metrics_by_server)

    with get_connection() as connection:
        result["capacity_v5"]["forecast_accuracy"] = (
            _update_capacity_forecast_accuracy(
                connection,
                result["capacity_v5"],
                _parse_time(result["generated_at"]),
            )
        )

    return result
