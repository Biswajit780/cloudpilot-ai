
"""Explainable, evidence-based operational intelligence."""

import re
from collections import defaultdict
from datetime import datetime, timezone, timedelta
from urllib.parse import urlparse

from src.api.database import get_connection
from src.api.service_manager import list_service_incidents
from src.api.infrastructure_manager import get_infrastructure_topology


SEVERITY_WEIGHT = {
    "CRITICAL": 35,
    "HIGH": 24,
    "MEDIUM": 14,
    "LOW": 7,
    "INFORMATIONAL": 2,
}


def _now():
    return datetime.now(timezone.utc)


def _parse_time(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except (TypeError, ValueError):
        return None


def normalize_pattern_key(component, message):
    """Normalize volatile values so recurring messages can be grouped."""
    text = f"{component or 'Unknown'} {message or ''}".lower()
    text = re.sub(r"[0-9a-f]{8}-[0-9a-f-]{27,}", "<id>", text)
    text = re.sub(r"\b(?:\d{1,3}\.){3}\d{1,3}\b", "<ip>", text)
    text = re.sub(r"\b\d+(?:\.\d+)?\b", "<number>", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text[:240]


def calculate_risk_score(active_incidents, active_forecasts):
    """Return a bounded, explainable operational risk score."""
    severity_points = sum(
        SEVERITY_WEIGHT.get(str(item.get("severity", "")).upper(), 2)
        for item in active_incidents
    )

    affected_servers = {
        item.get("server_id")
        for item in active_incidents
        if item.get("server_id")
    }

    service_failures = sum(
        1 for item in active_incidents
        if item.get("source") == "service"
    )

    forecast_points = sum(
        8 if str(item.get("severity", "")).upper() in ("CRITICAL", "HIGH")
        else 4
        for item in active_forecasts
    )

    factors = [
        {
            "name": "Active incident severity",
            "points": min(60, severity_points),
            "description": f"{len(active_incidents)} active confirmed incidents",
        },
        {
            "name": "Affected server spread",
            "points": min(15, len(affected_servers) * 5),
            "description": f"{len(affected_servers)} distinct affected servers",
        },
        {
            "name": "Service incidents",
            "points": min(10, service_failures * 5),
            "description": f"{service_failures} monitored-service incidents",
        },
        {
            "name": "Forecast warnings",
            "points": min(15, forecast_points),
            "description": f"{len(active_forecasts)} active forecast alerts",
        },
    ]

    score = sum(item["points"] for item in factors)
    level = (
        "CRITICAL" if score >= 75 else
        "HIGH" if score >= 50 else
        "ELEVATED" if score >= 25 else
        "LOW"
    )

    return {
        "score": score,
        "level": level,
        "factors": factors,
        "method": "DETERMINISTIC_WEIGHTED_EVIDENCE",
        "maximum_possible_score": 100,
    }

def _incident_record(source, row, server_lookup=None):
    server_id = row.get("server_id")
    hostname = row.get("hostname") or row.get("server_hostname")

    if not server_id and source == "service":
        url = row.get("service_url") or ""
        host = (urlparse(url).hostname or "").lower()
        match = (server_lookup or {}).get(host)
        if match:
            server_id, hostname = match

    incident_id = (
        row.get("incident_id") or row.get("alert_id") or
        f"{source}:{row.get('service_id', 'unknown')}"
    )

    return {
        "id": str(incident_id),
        "source": source,
        "server_id": server_id,
        "hostname": hostname,
        "component": row.get("component") or row.get("container_name")
                     or row.get("service_name") or "Unknown",
        "severity": str(row.get("severity") or "LOW").upper(),
        "status": str(row.get("status") or "UNKNOWN").upper(),
        "message": row.get("message") or "",
        "first_observed": row.get("first_observed") or row.get("created_at"),
        "last_observed": row.get("last_observed") or row.get("updated_at"),
        "resolved_at": row.get("resolved_at"),
        "event_count": int(row.get("event_count") or 1),
        "acknowledged": bool(row.get("acknowledged", False)),
    }


def _recommendations(incidents, forecasts):
    recommendations = []
    seen = set()

    def add(priority, title, reason, steps, source_ids):
        key = (title, tuple(sorted(source_ids)))
        if key in seen:
            return
        seen.add(key)
        recommendations.append({
            "priority": priority,
            "title": title,
            "reason": reason,
            "steps": steps,
            "evidence_ids": source_ids[:8],
            "execution": "MANUAL_APPROVAL_REQUIRED",
        })

    for item in incidents:
        text = (item["component"] + " " + item["message"]).lower()
        ids = [item["id"]]

        if "availability" in text or "offline" in text or "heartbeat" in text:
            add(
                "CRITICAL", "Investigate server availability",
                "A server is reported offline or its heartbeat is missing.",
                ["Verify that the server is powered on and reachable.",
                 "Check the CloudPilot agent process and service logs.",
                 "Verify API connectivity, agent configuration and heartbeat delivery.",
                 "Confirm whether the server is intentionally decommissioned before resolving the incident."],
                ids,
            )
        elif "disk" in text or "storage" in text:
            add(
                "HIGH", "Investigate disk capacity and growth",
                "A storage-related incident was detected.",
                ["Check filesystem usage and inode availability.",
                 "Identify large or rapidly growing directories.",
                 "Confirm retention and backup policies before cleanup."],
                ids,
            )
        elif "memory" in text:
            add(
                "HIGH", "Investigate memory pressure",
                "A memory-related incident was detected.",
                ["Inspect top memory-consuming processes or containers.",
                 "Check recent workload and deployment changes.",
                 "Review swap and memory trend history."],
                ids,
            )
        elif "cpu" in text:
            add(
                "HIGH", "Investigate CPU saturation",
                "A CPU-related incident was detected.",
                ["Identify processes consuming CPU.",
                 "Compare current load with historical baselines.",
                 "Check scheduled jobs and recent deployments."],
                ids,
            )
        elif "gateway" in text or "network" in text or "dns" in text:
            add(
                "HIGH", "Investigate network connectivity",
                "A network or DNS-related incident was detected.",
                ["Verify interface, gateway and route status.",
                 "Check packet loss, latency and DNS resolution.",
                 "Compare related incidents on the same server."],
                ids,
            )
        elif item["source"] == "container":
            add(
                "MEDIUM", "Inspect container health and recent changes",
                "A container incident requires investigation.",
                ["Inspect container state, health and restart history.",
                 "Review recent image or configuration changes.",
                 "Check resource limits and application logs."],
                ids,
            )
        elif item["source"] == "service":
            add(
                "HIGH", "Verify monitored service availability",
                "A monitored service incident was detected.",
                ["Check service endpoint reachability.",
                 "Review response status and latency history.",
                 "Verify dependencies and recent configuration changes."],
                ids,
            )
        else:
            add(
                "MEDIUM", "Investigate active incident",
                "An active incident requires investigation but does not match a specialized rule.",
                ["Review the original incident message and recent events.",
                 "Inspect related server, service and infrastructure health.",
                 "Compare recent changes and metric history before taking action."],
                ids,
            )

    for alert in forecasts:
        component = str(alert.get("component") or "resource").lower()
        add(
            "MEDIUM",
            f"Review forecast warning for {component}",
            "A predictive alert indicates a possible future threshold breach.",
            ["Review forecast history and recent metric samples.",
             "Validate whether the trend is sustained.",
             "Plan capacity or workload changes if the trend is confirmed."],
            [alert["id"]],
        )

    order = {"CRITICAL": 0, "HIGH": 1, "MEDIUM": 2, "LOW": 3}
    return sorted(recommendations, key=lambda item: order[item["priority"]])


def _rank_probable_causes(active_incidents, forecasts, topology):
    groups = defaultdict(list)

    for item in active_incidents:
        key = (item.get("server_id"), item.get("component"))
        groups[key].append(item)

    nodes = {node.get("id"): node for node in topology.get("nodes", [])}
    edges = topology.get("edges", [])
    ranked = []

    for (server_id, component), items in groups.items():
        severity_score = max(
            SEVERITY_WEIGHT.get(item["severity"], 2) for item in items
        )

        recurrence_score = min(20, max(0, len(items) - 1) * 5)

        forecast_matches = [
            alert for alert in forecasts
            if server_id and alert.get("server_id") == server_id
        ]
        forecast_score = min(15, len(forecast_matches) * 5)

        related_node_ids = {
            node.get("id")
            for node in nodes.values()
            if server_id and node.get("server_id") == server_id
        }

        dependency_edges = sum(
            1 for edge in edges
            if edge.get("source") in related_node_ids
            or edge.get("target") in related_node_ids
        )

        # Topology is supporting context, not proof of causal direction.
        # A large graph must not dominate the incident evidence score.
        dependency_score = 2 if dependency_edges else 0

        score = min(
            100,
            severity_score + recurrence_score +
            forecast_score + dependency_score,
        )

        evidence = [
            f"{len(items)} active incident(s) share this server/component.",
            f"Highest observed severity: {items[0]['severity']}.",
        ]

        if forecast_matches:
            evidence.append(
                f"{len(forecast_matches)} forecast alert(s) exist on the same server."
            )

        if dependency_edges:
            evidence.append(
                f"{dependency_edges} discovered topology relationship(s) provide context "
                "(supporting evidence only; not proof of causation)."
            )

        ranked.append({
            "server_id": server_id,
            "component": component,
            "hostname": items[0].get("hostname"),
            "score": score,
            "confidence_label": (
                "STRONG_EVIDENCE" if score >= 70 else
                "MODERATE_EVIDENCE" if score >= 40 else
                "LIMITED_EVIDENCE"
            ),
            "incident_ids": [item["id"] for item in items],
            "evidence": evidence,
            "interpretation": "Probable cause candidate, not confirmed causation.",
        })

    ranked.sort(key=lambda item: item["score"], reverse=True)
    return ranked[:10]

def _recurring_patterns(incidents):
    """Group genuine failure episodes from the previous seven days."""
    cutoff = _now() - timedelta(days=7)
    groups = defaultdict(list)

    recovery_phrases = (
        "returned to normal",
        "back to normal",
        "recovered",
        "recovery completed",
        "restored",
        "resolved",
        "healthy again",
        "returned to healthy",
        "cleared",
    )

    for item in incidents:
        message = str(item.get("message") or "").lower()

        # Recovery notifications are outcomes, not new failure episodes.
        if any(phrase in message for phrase in recovery_phrases):
            continue

        timestamp = (
            _parse_time(item.get("last_observed"))
            or _parse_time(item.get("first_observed"))
        )

        if timestamp and timestamp < cutoff:
            continue

        key = normalize_pattern_key(
            item.get("component") or "Unknown",
            item.get("message") or "",
        )
        groups[key].append(item)

    patterns = []

    for key, items in groups.items():
        if len(items) < 2:
            continue

        timestamps = [
            timestamp
            for item in items
            for timestamp in (
                _parse_time(item.get("first_observed")),
                _parse_time(item.get("last_observed")),
            )
            if timestamp
        ]

        first_seen = min(timestamps).isoformat() if timestamps else None
        last_seen = max(timestamps).isoformat() if timestamps else None

        active_count = sum(
            1 for item in items
            if str(item.get("status") or "").upper()
            in ("ACTIVE", "INVESTIGATION REQUIRED")
        )

        patterns.append({
            "pattern": key,
            "count": len(items),
            "recurrence_count": len(items),
            "active_count": active_count,
            "historical_count": len(items) - active_count,
            "state": "ACTIVE" if active_count else "HISTORICAL",
            "first_seen": first_seen,
            "last_seen": last_seen,
            "sources": sorted({item["source"] for item in items}),
            "servers": sorted({
                item["hostname"] or item["server_id"]
                for item in items
                if item.get("hostname") or item.get("server_id")
            }),
            "latest": last_seen or "",
            "incident_ids": [item["id"] for item in items[:10]],
        })

    patterns.sort(
        key=lambda item: (
            item["active_count"] > 0,
            item["recurrence_count"],
            item["latest"],
        ),
        reverse=True,
    )

    return patterns[:15]



def _deduplication_intelligence(incidents):
    """Identify possible duplicate representations without deleting records."""
    groups = defaultdict(list)

    for item in incidents:
        server_id = item.get("server_id")
        if not server_id:
            continue

        fingerprint = normalize_pattern_key(
            item.get("component"),
            item.get("message"),
        )
        groups[(server_id, fingerprint)].append(item)

    candidates = []
    for (server_id, fingerprint), items in groups.items():
        sources = sorted({item["source"] for item in items})
        if len(items) < 2 or len(sources) < 2:
            continue

        candidates.append({
            "fingerprint": fingerprint,
            "server_id": server_id,
            "hostname": items[0].get("hostname"),
            "incident_count": len(items),
            "sources": sources,
            "incident_ids": [item["id"] for item in items],
            "classification": "POSSIBLE_CROSS_SOURCE_DUPLICATE",
            "disclaimer": (
                "Similar normalized messages on the same server; "
                "manual verification is required before treating these as duplicates."
            ),
        })

    candidates.sort(key=lambda item: item["incident_count"], reverse=True)

    return {
        "candidate_count": len(candidates),
        "represented_incidents": sum(
            item["incident_count"] for item in candidates
        ),
        "candidates": candidates[:50],
        "records_preserved": True,
    }


def _investigation_groups(active_incidents):
    """Group active incidents on the same server for coordinated investigation."""
    groups = defaultdict(list)

    for item in active_incidents:
        key = item.get("server_id") or f"unmapped:{item['id']}"
        groups[key].append(item)

    results = []
    for server_key, items in groups.items():
        if len(items) < 2:
            continue

        items.sort(
            key=lambda item: (
                -SEVERITY_WEIGHT.get(item.get("severity"), 2),
                item.get("last_observed") or "",
            ),
            reverse=False,
        )

        results.append({
            "group_id": f"investigation:{server_key}",
            "server_id": items[0].get("server_id"),
            "hostname": items[0].get("hostname"),
            "incident_count": len(items),
            "highest_severity": items[0].get("severity"),
            "sources": sorted({item["source"] for item in items}),
            "components": sorted({item["component"] for item in items}),
            "incident_ids": [item["id"] for item in items],
            "interpretation": (
                "Incidents share a server and are grouped for investigation. "
                "This relationship does not establish causation."
            ),
        })

    results.sort(
        key=lambda item: (
            -SEVERITY_WEIGHT.get(item["highest_severity"], 2),
            -item["incident_count"],
        )
    )

    return results[:50]


def _recovery_intelligence(incidents):
    """Summarize recovered incidents and measurable recovery durations."""
    recovered_statuses = {
        "RECOVERED", "RESOLVED", "CLOSED", "RECOVERY OBSERVED"
    }

    recovered = [
        item for item in incidents
        if item.get("status") in recovered_statuses
    ]

    durations = []
    for item in recovered:
        start = _parse_time(item.get("first_observed"))
        end = _parse_time(item.get("resolved_at") or item.get("last_observed"))

        if start and end and end >= start:
            durations.append((end - start).total_seconds() / 60)

    durations.sort()

    average = round(sum(durations) / len(durations), 2) if durations else None
    median = (
        round(durations[len(durations) // 2], 2)
        if len(durations) % 2
        else round(
            (durations[len(durations) // 2 - 1] + durations[len(durations) // 2]) / 2,
            2,
        )
        if durations else None
    )

    return {
        "recovered_incidents": len(recovered),
        "measurable_recoveries": len(durations),
        "average_recovery_minutes": average,
        "median_recovery_minutes": median,
        "longest_recovery_minutes": round(max(durations), 2) if durations else None,
        "duration_basis": "first_observed_to_resolved_at_or_last_observed",
        "limitations": (
            "Duration is approximate when resolved_at is unavailable; "
            "last_observed is used as a fallback."
        ),
    }


def _record_risk_history(risk):
    """Persist sparse risk snapshots without writing on every dashboard poll."""
    now = _now()
    now_text = now.isoformat()

    with get_connection() as connection:
        connection.execute("""
            CREATE TABLE IF NOT EXISTS operations_risk_history (
                snapshot_id INTEGER PRIMARY KEY AUTOINCREMENT,
                score INTEGER NOT NULL,
                level TEXT NOT NULL,
                recorded_at TEXT NOT NULL
            )
        """)

        latest = connection.execute("""
            SELECT score, level, recorded_at
            FROM operations_risk_history
            ORDER BY snapshot_id DESC
            LIMIT 1
        """).fetchone()

        should_record = latest is None

        if latest:
            previous_time = _parse_time(latest["recorded_at"])
            previous_score = int(latest["score"])
            should_record = (
                previous_score != risk["score"]
                or previous_time is None
                or now - previous_time >= timedelta(minutes=15)
            )

        if should_record:
            connection.execute("""
                INSERT INTO operations_risk_history(score, level, recorded_at)
                VALUES (?, ?, ?)
            """, (risk["score"], risk["level"], now_text))

        rows = connection.execute("""
            SELECT score, level, recorded_at
            FROM operations_risk_history
            WHERE recorded_at >= ?
            ORDER BY snapshot_id DESC
            LIMIT 48
        """, ((now - timedelta(days=7)).isoformat(),)).fetchall()

    history = [dict(row) for row in reversed(rows)]
    previous = history[-2] if len(history) >= 2 else None

    delta = (
        risk["score"] - int(previous["score"])
        if previous else 0
    )

    return {
        "current_score": risk["score"],
        "change": delta,
        "direction": (
            "INCREASED" if delta > 0 else
            "DECREASED" if delta < 0 else
            "UNCHANGED"
        ),
        "previous_score": int(previous["score"]) if previous else None,
        "history": history,
        "retention_days": 7,
        "sampling_policy": (
            "A snapshot is stored when risk changes or at least 15 minutes pass."
        ),
    }


def get_operations_intelligence(log_incidents=None):
    """Build consolidated incident, risk, pattern and recommendation views."""
    log_incidents = log_incidents or []

    with get_connection() as connection:
        servers = connection.execute(
            "SELECT server_id, hostname, ip_address FROM servers"
        ).fetchall()

        server_lookup = {}
        for server in servers:
            pair = (server["server_id"], server["hostname"])
            for value in (server["hostname"], server["ip_address"]):
                if value:
                    server_lookup[str(value).lower()] = pair

        server_rows = connection.execute(
            "SELECT * FROM server_incidents ORDER BY last_observed DESC"
        ).fetchall()
        container_rows = connection.execute(
            "SELECT * FROM container_incidents ORDER BY last_observed DESC"
        ).fetchall()
        forecast_rows = connection.execute("""
            SELECT * FROM forecast_alerts
            WHERE status IN ('ACTIVE', 'OPEN')
            ORDER BY updated_at DESC
        """).fetchall()

    incidents = [
        _incident_record("server", dict(row), server_lookup)
        for row in server_rows
    ]
    incidents.extend(
        _incident_record("container", dict(row), server_lookup)
        for row in container_rows
    )

    try:
        service_rows = list_service_incidents(active_only=False)
    except Exception:
        service_rows = []

    incidents.extend(
        _incident_record("service", dict(row), server_lookup)
        for row in service_rows
    )
    incidents.extend(
        _incident_record("log", dict(row), server_lookup)
        for row in log_incidents
    )

    forecasts = []
    for row in forecast_rows:
        item = dict(row)
        forecasts.append({
            "id": str(item["alert_id"]),
            "source": "forecast",
            "server_id": item.get("server_id"),
            "component": item.get("component"),
            "severity": str(item.get("severity") or "LOW").upper(),
            "status": item.get("status"),
            "message": item.get("message") or "",
            "estimated_minutes": item.get("estimated_minutes"),
            "created_at": item.get("created_at"),
        })

    active = [
        item for item in incidents
        if item["status"] in ("ACTIVE", "INVESTIGATION REQUIRED")
    ]

    try:
        topology = get_infrastructure_topology()
    except Exception:
        topology = {"nodes": [], "edges": []}

    risk = calculate_risk_score(active, forecasts)
    probable_causes = _rank_probable_causes(active, forecasts, topology)
    patterns = _recurring_patterns(incidents)
    recommendations = _recommendations(active, forecasts)
    risk_history = _record_risk_history(risk)

    source_counts = {}
    for item in incidents:
        source_counts[item["source"]] = source_counts.get(item["source"], 0) + 1

    incidents.sort(
        key=lambda item: (
            item["status"] not in ("ACTIVE", "INVESTIGATION REQUIRED"),
            -SEVERITY_WEIGHT.get(item["severity"], 2),
            item.get("last_observed") or "",
        ),
        reverse=False,
    )

    return {
        "generated_at": _now().isoformat(),
        "deduplication": _deduplication_intelligence(incidents),
        "investigation_groups": _investigation_groups(active),
        "recovery_intelligence": _recovery_intelligence(incidents),
        "risk_history": risk_history,
        "risk_change": risk_history["change"],
        "summary": {
            "total_incidents": len(incidents),
            "active_incidents": len(active),
            "forecast_alerts": len(forecasts),
            "recurring_patterns": len(patterns),
            "recommendations": len(recommendations),
            "source_counts": source_counts,
        },
        "risk": risk,
        "incidents": incidents[:250],
        "forecasts": forecasts[:100],
        "probable_causes": probable_causes,
        "recurring_patterns": patterns,
        "recommendations": recommendations,
        "limitations": [
            "Probable causes are ranked from available evidence, not proven causation.",
            "Temporal and topology relationships do not establish causal direction.",
            "Forecast alerts are predictive signals and are not counted as confirmed incidents.",
            "Service-to-server mapping is inferred from service URL hostnames when possible.",
        ],
    }
