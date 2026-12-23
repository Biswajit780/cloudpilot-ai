
from datetime import datetime, timedelta, timezone
from statistics import mean, median


def _parse_time(value):
    if not value:
        return None
    try:
        result = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if result.tzinfo is None:
            result = result.replace(tzinfo=timezone.utc)
        return result.astimezone(timezone.utc)
    except (ValueError, TypeError):
        return None


def _seconds(start, end):
    if not start or not end:
        return None
    return max(0, int((end - start).total_seconds()))


def _merge_intervals(intervals):
    """Merge overlapping outage intervals to avoid double-counting."""
    if not intervals:
        return []

    intervals = sorted(intervals, key=lambda item: item[0])
    merged = [list(intervals[0])]

    for start, end in intervals[1:]:
        previous = merged[-1]
        if start <= previous[1]:
            previous[1] = max(previous[1], end)
        else:
            merged.append([start, end])

    return [(start, end) for start, end in merged]


def _window_metrics(server, incidents, now, days, sla_target):
    window_start = now - timedelta(days=days)
    registered = _parse_time(server.get("registered_at"))

    if registered is None:
        return {
            "window_days": days,
            "recorded_availability_percent": None,
            "recorded_downtime_seconds": None,
            "registered_observation_seconds": None,
            "outage_count": 0,
            "mtbf_seconds": None,
            "mttr_seconds": None,
            "sla_target_percent": sla_target,
            "sla_assessment": "NOT_VERIFIABLE",
            "evidence_status": "REGISTRATION_TIME_UNAVAILABLE",
        }

    observation_start = max(window_start, registered)
    observation_seconds = _seconds(observation_start, now)

    if observation_seconds is None or observation_seconds <= 0:
        return {
            "window_days": days,
            "recorded_availability_percent": None,
            "recorded_downtime_seconds": None,
            "registered_observation_seconds": 0,
            "outage_count": 0,
            "mtbf_seconds": None,
            "mttr_seconds": None,
            "sla_target_percent": sla_target,
            "sla_assessment": "NOT_VERIFIABLE",
            "evidence_status": "INSUFFICIENT_HISTORY",
        }

    intervals = []
    outage_starts = []
    recovery_durations = []

    for incident in incidents:
        start = _parse_time(incident.get("first_observed"))
        if start is None or start > now:
            continue

        status = str(incident.get("status", "")).upper()
        end = _parse_time(incident.get("resolved_at")) if status == "RECOVERED" else now

        if end is None:
            continue
        end = min(end, now)

        if end < observation_start or start > now:
            continue

        clipped_start = max(start, observation_start)
        clipped_end = min(end, now)

        if clipped_end > clipped_start:
            intervals.append((clipped_start, clipped_end))

        if window_start <= start <= now:
            outage_starts.append(start)

        if status == "RECOVERED":
            duration = _seconds(start, end)
            if duration is not None:
                recovery_durations.append(duration)

    merged = _merge_intervals(intervals)
    downtime_seconds = sum(_seconds(start, end) for start, end in merged)

    downtime_seconds = min(observation_seconds, downtime_seconds)
    available_seconds = max(0, observation_seconds - downtime_seconds)

    availability = round(
        (available_seconds / observation_seconds) * 100,
        4,
    )

    # This is a registration/incident-derived estimate, not verified SLA uptime.
    mtbf = (
        round(available_seconds / len(outage_starts), 2)
        if outage_starts else None
    )

    mttr = round(mean(recovery_durations), 2) if recovery_durations else None

    return {
        "window_days": days,
        "recorded_availability_percent": availability,
        "recorded_downtime_seconds": downtime_seconds,
        "registered_observation_seconds": observation_seconds,
        "outage_count": len(outage_starts),
        "mtbf_seconds": mtbf,
        "mttr_seconds": mttr,
        "sla_target_percent": sla_target,
        "sla_assessment": "NOT_VERIFIABLE",
        "estimate_meets_target": availability >= sla_target,
        "evidence_status": "INCIDENT_DERIVED_ESTIMATE",
    }


def build_server_reliability_intelligence(
    servers,
    incidents,
    sla_target=99.9,
    now=None,
):
    """Calculate incident-derived reliability metrics without claiming verified SLA."""

    if not isinstance(sla_target, (int, float)) or not 90 <= sla_target <= 100:
        raise ValueError("SLA target must be between 90 and 100.")

    current = now or datetime.now(timezone.utc)
    if current.tzinfo is None:
        current = current.replace(tzinfo=timezone.utc)
    current = current.astimezone(timezone.utc)

    availability_incidents = [
        item for item in incidents
        if str(item.get("component", "")).lower() == "availability"
    ]

    by_server = {}
    for incident in availability_incidents:
        by_server.setdefault(incident.get("server_id"), []).append(incident)

    server_results = []

    for server in servers:
        server_id = server.get("server_id")
        history = by_server.get(server_id, [])

        windows = {
            f"{days}d": _window_metrics(
                server, history, current, days, float(sla_target)
            )
            for days in (7, 30, 90)
        }

        registered = _parse_time(server.get("registered_at"))
        recoveries = [
            item for item in history
            if str(item.get("status", "")).upper() == "RECOVERED"
        ]

        recovery_durations = []
        for incident in recoveries:
            start = _parse_time(incident.get("first_observed"))
            end = _parse_time(incident.get("resolved_at"))
            duration = _seconds(start, end)
            if duration is not None:
                recovery_durations.append(duration)

        last_heartbeat = server.get("last_heartbeat") or server.get("last_seen")

        server_results.append({
            "server_id": server_id,
            "hostname": server.get("hostname"),
            "agent_health": server.get("agent_health", "UNKNOWN"),
            "registered_at": server.get("registered_at"),
            "last_heartbeat": last_heartbeat,
            "availability_windows": windows,
            "recorded_outage_count": len(history),
            "recovered_outage_count": len(recoveries),
            "average_recovery_seconds": (
                round(mean(recovery_durations), 2)
                if recovery_durations else None
            ),
            "median_recovery_seconds": (
                round(median(recovery_durations), 2)
                if recovery_durations else None
            ),
            "mtbf_basis": (
                "Estimated registered observation time minus recorded downtime, "
                "divided by recorded outage starts."
            ),
        })

    ranking = sorted(
        server_results,
        key=lambda item: (
            item["availability_windows"]["30d"]["recorded_availability_percent"]
            is None,
            item["availability_windows"]["30d"]["recorded_availability_percent"]
            if item["availability_windows"]["30d"]["recorded_availability_percent"] is not None
            else 101,
        ),
    )

    timeline = []
    for incident in availability_incidents:
        timeline.append({
            "incident_id": incident.get("incident_id"),
            "server_id": incident.get("server_id"),
            "hostname": incident.get("hostname"),
            "status": incident.get("status"),
            "severity": incident.get("severity"),
            "started_at": incident.get("first_observed"),
            "resolved_at": incident.get("resolved_at"),
            "duration_seconds": incident.get("duration_seconds"),
            "message": incident.get("message"),
        })

    timeline.sort(
        key=lambda item: item.get("started_at") or "",
        reverse=True,
    )

    return {
        "generated_at": current.isoformat(),
        "sla_target_percent": float(sla_target),
        "summary": {
            "server_count": len(server_results),
            "servers_with_30d_estimate": sum(
                item["availability_windows"]["30d"]["recorded_availability_percent"]
                is not None for item in server_results
            ),
            "sla_verifiable_servers": 0,
            "recorded_availability_incidents": len(availability_incidents),
            "sla_assessment": "NOT_VERIFIABLE",
        },
        "servers": server_results,
        "reliability_ranking": ranking,
        "outage_timeline": timeline[:50],
        "methodology": {
            "availability": (
                "Incident-derived estimate: registered observation time minus "
                "recorded availability incident intervals. Overlapping intervals "
                "are merged."
            ),
            "sla": (
                "Not verifiable because continuous heartbeat/monitoring coverage "
                "history is not currently retained."
            ),
            "mtbf": (
                "Approximation based on registration time and recorded outages; "
                "not a statistically validated MTBF."
            ),
            "mttr": (
                "Mean duration from recorded incident first_observed to resolved_at."
            ),
            "telemetry": (
                "Missing heartbeat periods are not automatically treated as "
                "confirmed downtime. Incident detection timestamps may be later "
                "than the actual outage start."
            ),
        },
    }


def get_server_reliability_intelligence(sla_target=99.9):
    from src.api.server_manager import get_servers
    from src.api.server_incident_manager import get_server_incidents

    servers = get_servers()
    incidents = get_server_incidents().get("incidents", [])

    return build_server_reliability_intelligence(
        servers,
        incidents,
        sla_target=sla_target,
    )
