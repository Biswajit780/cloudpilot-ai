
from datetime import datetime, timezone
from statistics import mean, median


def _parse_time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (ValueError, TypeError):
        return None


def _duration_seconds(start, end):
    start_time = _parse_time(start)
    end_time = _parse_time(end)
    if not start_time or not end_time:
        return None
    return max(0, int((end_time - start_time).total_seconds()))


def build_server_availability_intelligence(servers, incidents, now=None):
    """Build read-only availability and recovery intelligence."""

    current_time = now or datetime.now(timezone.utc)
    if current_time.tzinfo is None:
        current_time = current_time.replace(tzinfo=timezone.utc)

    availability_incidents = [
        item for item in incidents
        if str(item.get("component", "")).lower() == "availability"
    ]

    by_server = {}
    for incident in availability_incidents:
        by_server.setdefault(incident.get("server_id"), []).append(incident)

    server_records = []

    for server in servers:
        server_id = server.get("server_id")
        server_incidents = by_server.get(server_id, [])

        active = [
            item for item in server_incidents
            if str(item.get("status", "")).upper() == "ACTIVE"
        ]
        recovered = [
            item for item in server_incidents
            if str(item.get("status", "")).upper() == "RECOVERED"
        ]

        health = str(server.get("agent_health") or "UNKNOWN").upper()
        if health not in {"ONLINE", "STALE", "OFFLINE"}:
            health = "UNKNOWN"

        if health == "OFFLINE":
            priority = 90
            priority_label = "CRITICAL"
        elif health == "STALE":
            priority = 55
            priority_label = "ELEVATED"
        elif health == "UNKNOWN":
            priority = 35
            priority_label = "REVIEW"
        else:
            priority = 0
            priority_label = "NORMAL"

        if active:
            priority = min(100, priority + 10)
        if len(recovered) >= 2:
            priority = min(100, priority + 5)

        if priority >= 90:
            priority_label = "CRITICAL"
        elif priority >= 60:
            priority_label = "HIGH"
        elif priority >= 35:
            priority_label = "REVIEW"
        elif priority > 0:
            priority_label = "ELEVATED"
        else:
            priority_label = "NORMAL"

        active_outage = None
        if active:
            active_outage = max(
                active,
                key=lambda item: item.get("first_observed") or ""
            )

        outage_duration = None
        if active_outage:
            outage_duration = _duration_seconds(
                active_outage.get("first_observed"),
                current_time.isoformat(),
            )

        server_records.append({
            "server_id": server_id,
            "hostname": server.get("hostname"),
            "ip_address": server.get("ip_address"),
            "server_status": server.get("status", "UNKNOWN"),
            "agent_health": health,
            "heartbeat_age_seconds": server.get("heartbeat_age_seconds"),
            "last_heartbeat": server.get("last_heartbeat") or server.get("last_seen"),
            "availability_classification": health,
            "investigation_priority": priority,
            "priority_level": priority_label,
            "active_availability_incidents": len(active),
            "historical_availability_incidents": len(server_incidents),
            "recovered_availability_incidents": len(recovered),
            "active_outage_started_at": (
                active_outage.get("first_observed") if active_outage else None
            ),
            "active_outage_duration_seconds": outage_duration,
        })

    priority_order = {"CRITICAL": 0, "HIGH": 1, "REVIEW": 2, "ELEVATED": 3, "NORMAL": 4}
    server_records.sort(
        key=lambda item: (
            priority_order.get(item["priority_level"], 5),
            -item["investigation_priority"],
            item.get("hostname") or "",
        )
    )

    recovered_incidents = [
        item for item in availability_incidents
        if str(item.get("status", "")).upper() == "RECOVERED"
    ]

    recovery_durations = [
        duration for duration in (
            item.get("duration_seconds")
            if item.get("duration_seconds") is not None
            else _duration_seconds(
                item.get("first_observed"),
                item.get("resolved_at"),
            )
            for item in recovered_incidents
        )
        if duration is not None
    ]

    counts = {
        "total": len(server_records),
        "online": sum(x["availability_classification"] == "ONLINE" for x in server_records),
        "stale": sum(x["availability_classification"] == "STALE" for x in server_records),
        "offline": sum(x["availability_classification"] == "OFFLINE" for x in server_records),
        "unknown": sum(x["availability_classification"] == "UNKNOWN" for x in server_records),
        "active_outages": sum(x["active_availability_incidents"] > 0 for x in server_records),
        "servers_requiring_investigation": sum(
            x["priority_level"] in {"CRITICAL", "HIGH", "REVIEW"}
            for x in server_records
        ),
    }

    return {
        "generated_at": current_time.isoformat(),
        "summary": counts,
        "recovery_intelligence": {
            "recovered_outages": len(recovered_incidents),
            "measurable_recoveries": len(recovery_durations),
            "average_recovery_seconds": (
                round(mean(recovery_durations), 2) if recovery_durations else None
            ),
            "median_recovery_seconds": (
                round(median(recovery_durations), 2) if recovery_durations else None
            ),
            "longest_recovery_seconds": (
                max(recovery_durations) if recovery_durations else None
            ),
            "duration_basis": "Availability incident first_observed to resolved_at.",
            "limitations": (
                "Recovery durations are based on recorded incident lifecycle timestamps. "
                "They are not independent proof of continuous network availability."
            ),
        },
        "servers": server_records,
        "limitations": [
            "ONLINE, STALE and OFFLINE classifications use existing agent heartbeat health.",
            "Investigation priority is a deterministic triage score, not a failure probability.",
            "Historical recovery metrics include only availability incidents with measurable durations.",
            "No server registrations, incidents or historical metrics are modified by this analysis.",
        ],
    }


def get_server_availability_intelligence():
    from src.api.server_manager import get_servers
    from src.api.server_incident_manager import get_server_incidents

    servers = get_servers()
    incidents = get_server_incidents().get("incidents", [])

    return build_server_availability_intelligence(servers, incidents)
