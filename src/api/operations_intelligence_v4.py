
import re
import uuid
from datetime import datetime, timezone, timedelta

from src.api.database import get_connection


EVENT_TABLES = {
    "SERVER": "server_incident_events",
    "CONTAINER": "container_incident_events",
    "SERVICE": "service_incident_events",
}

INCIDENT_TABLES = {
    "SERVER": "server_incidents",
    "CONTAINER": "container_incidents",
    "SERVICE": "service_incidents",
}


def _now():
    return datetime.now(timezone.utc).isoformat()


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


def _table_exists(connection, table):
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,),
    ).fetchone()
    return row is not None


def _columns(connection, table):
    if not _table_exists(connection, table):
        return set()
    return {
        row["name"]
        for row in connection.execute(
            f'PRAGMA table_info("{table}")'
        ).fetchall()
    }


def _records(connection, table):
    if not _table_exists(connection, table):
        return []
    return [
        dict(row)
        for row in connection.execute(
            f'SELECT * FROM "{table}"'
        ).fetchall()
    ]


def _first(row, *names, default=None):
    for name in names:
        value = row.get(name)
        if value is not None:
            return value
    return default


def _normalise(value):
    value = re.sub(r"https?://", "", str(value or "").lower())
    value = re.sub(r"\b\d+(?:\.\d+)?\b", "<n>", value)
    value = re.sub(r"[^a-z0-9]+", " ", value)
    return " ".join(value.split())[:180]


def _incident_records(connection):
    result = []

    for source, table in INCIDENT_TABLES.items():
        for row in _records(connection, table):
            incident_id = _first(row, "incident_id", "id")
            if not incident_id:
                continue

            component = _first(
                row, "component", "container_name", "service_name",
                "name", default=source.title()
            )

            result.append({
                "incident_id": str(incident_id),
                "source": source,
                "server_id": _first(row, "server_id"),
                "service_id": _first(row, "service_id"),
                "component": str(component),
                "severity": str(_first(row, "severity", default="UNKNOWN")),
                "status": str(_first(row, "status", default="UNKNOWN")),
                "message": str(_first(row, "message", default="")),
                "first_observed": _first(
                    row, "first_observed", "created_at"
                ),
                "last_observed": _first(
                    row, "last_observed", "updated_at", "created_at"
                ),
                "resolved_at": _first(row, "resolved_at"),
                "event_count": int(_first(row, "event_count", default=1) or 1),
                "acknowledged": bool(_first(row, "acknowledged", default=0)),
                "acknowledged_by": _first(row, "acknowledged_by"),
                "acknowledged_at": _first(row, "acknowledged_at"),
            })

    service_names = {}
    if _table_exists(connection, "monitored_services"):
        for row in _records(connection, "monitored_services"):
            service_names[str(row.get("service_id"))] = {
                "name": row.get("name"),
                "url": row.get("url"),
            }

    for incident in result:
        if incident["source"] == "SERVICE":
            service = service_names.get(str(incident["service_id"]), {})
            incident["component"] = (
                service.get("name") or incident["component"]
            )
            incident["service_url"] = service.get("url")

    return result


def _event_timeline(connection, incidents):
    incident_map = {
        (item["source"], item["incident_id"]): item
        for item in incidents
    }
    timeline = []

    for source, table in EVENT_TABLES.items():
        for event in _records(connection, table):
            incident_id = str(event.get("incident_id") or "")
            incident = incident_map.get((source, incident_id))
            if not incident:
                continue

            timeline.append({
                "event_id": event.get("event_id"),
                "incident_id": incident_id,
                "source": source,
                "server_id": incident.get("server_id"),
                "component": incident.get("component"),
                "severity": incident.get("severity"),
                "event_type": str(event.get("event_type") or "UNKNOWN"),
                "message": str(event.get("message") or ""),
                "actor": event.get("actor"),
                "created_at": event.get("created_at"),
            })

    timeline.sort(
        key=lambda item: _parse_time(item.get("created_at"))
        or datetime.min.replace(tzinfo=timezone.utc),
        reverse=True,
    )
    return timeline


def _recurrence(incidents, days=30):
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    groups = {}

    for item in incidents:
        first = _parse_time(item.get("first_observed"))
        if not first or first < cutoff:
            continue

        key = (
            item.get("server_id") or item.get("service_id") or "unknown",
            _normalise(item.get("component")),
            _normalise(item.get("message")),
        )
        groups.setdefault(key, []).append(item)

    patterns = []
    for key, items in groups.items():
        if len(items) < 2:
            continue

        items.sort(
            key=lambda item: _parse_time(item.get("first_observed"))
            or datetime.max.replace(tzinfo=timezone.utc)
        )

        pairs = []
        for previous, current in zip(items, items[1:]):
            previous_end = (
                _parse_time(previous.get("resolved_at"))
                or _parse_time(previous.get("last_observed"))
            )
            current_start = _parse_time(current.get("first_observed"))

            if previous_end and current_start and current_start >= previous_end:
                pairs.append({
                    "previous_incident_id": previous["incident_id"],
                    "next_incident_id": current["incident_id"],
                    "gap_hours": round(
                        (current_start - previous_end).total_seconds() / 3600,
                        2,
                    ),
                })

        patterns.append({
            "identity": key[0],
            "component": items[0]["component"],
            "pattern": items[0]["message"][:240],
            "incident_count": len(items),
            "active_count": sum(
                item["status"].upper() in ("ACTIVE", "INVESTIGATION REQUIRED")
                for item in items
            ),
            "incident_ids": [item["incident_id"] for item in items],
            "recovered_then_recurred_pairs": pairs,
            "recurrence_confirmed": bool(pairs),
            "first_seen": items[0]["first_observed"],
            "last_seen": items[-1]["last_observed"],
        })

    patterns.sort(
        key=lambda item: (
            item["recurrence_confirmed"],
            item["incident_count"],
        ),
        reverse=True,
    )
    return patterns


def _service_dependency_impact(incidents):
    try:
        from src.api.infrastructure_manager import get_infrastructure_topology
        topology = get_infrastructure_topology()
    except Exception:
        topology = {}

    nodes = {
        item.get("id"): item
        for item in topology.get("nodes", [])
        if item.get("id")
    }
    edges = topology.get("edges", [])

    targets = [
        edge for edge in edges
        if edge.get("relationship") == "TARGETS"
    ]

    active_server_ids = {
        item.get("server_id")
        for item in incidents
        if item.get("server_id")
        and item.get("status", "").upper()
        in ("ACTIVE", "INVESTIGATION REQUIRED")
    }

    impacted = []
    for edge in targets:
        target = nodes.get(edge.get("target"), {})
        source = nodes.get(edge.get("source"), {})
        if target.get("server_id") not in active_server_ids:
            continue

        impacted.append({
            "service_node": edge.get("source"),
            "service": source.get("label") or edge.get("source"),
            "server_node": edge.get("target"),
            "server": target.get("label"),
            "server_id": target.get("server_id"),
            "relationship": "TARGETS",
            "evidence": "Observed infrastructure topology edge",
            "causation_claimed": False,
        })

    return {
        "impacted_service_edges": impacted,
        "count": len(impacted),
        "active_affected_server_count": len(active_server_ids),
        "limitations": [
            "Only explicitly discovered TARGETS relationships are included.",
            "A dependency edge indicates exposure, not confirmed service impact.",
            "Missing topology edges are not interpreted as proof of independence.",
        ],
    }


def _risk_trend(connection):
    if not _table_exists(connection, "operations_risk_history"):
        return {"snapshots": [], "count": 0}

    rows = connection.execute("""
        SELECT snapshot_id, score, level, recorded_at
        FROM operations_risk_history
        ORDER BY recorded_at DESC
        LIMIT 48
    """).fetchall()

    snapshots = [dict(row) for row in reversed(rows)]
    return {
        "snapshots": snapshots,
        "count": len(snapshots),
        "window": "Latest 48 stored snapshots",
    }


def _forecast_indicators():
    try:
        from src.api.forecast_manager import get_forecast_alerts
        result = get_forecast_alerts()
        alerts = result.get("alerts", []) if isinstance(result, dict) else []
    except Exception:
        alerts = []

    active = [
        item for item in alerts
        if str(item.get("status", "")).upper()
        in ("ACTIVE", "OPEN", "WARNING", "CRITICAL", "HIGH")
    ]

    severity_counts = {}
    for item in active:
        severity = str(item.get("severity", "UNKNOWN")).upper()
        severity_counts[severity] = severity_counts.get(severity, 0) + 1

    return {
        "active_forecast_alerts": len(active),
        "severity_summary": severity_counts,
        "alerts": active[:25],
        "interpretation": (
            "Forecast alerts are leading indicators, not calibrated "
            "incident probabilities."
        ),
    }


def _ensure_outcome_table(connection):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS operations_recommendation_outcomes (
            outcome_id TEXT PRIMARY KEY,
            recommendation_key TEXT NOT NULL,
            outcome TEXT NOT NULL,
            notes TEXT,
            recorded_by TEXT,
            created_at TEXT NOT NULL
        )
    """)
    connection.execute("""
        CREATE INDEX IF NOT EXISTS idx_operations_recommendation_outcomes
        ON operations_recommendation_outcomes(
            recommendation_key, created_at DESC
        )
    """)


def get_operations_intelligence_v4():
    with get_connection() as connection:
        _ensure_outcome_table(connection)
        incidents = _incident_records(connection)
        timeline = _event_timeline(connection, incidents)
        recurrence = _recurrence(incidents)
        risk_trend = _risk_trend(connection)
        outcomes = [
            dict(row)
            for row in connection.execute("""
                SELECT outcome_id, recommendation_key, outcome,
                       notes, recorded_by, created_at
                FROM operations_recommendation_outcomes
                ORDER BY created_at DESC
                LIMIT 100
            """).fetchall()
        ]

    active = [
        item for item in incidents
        if item["status"].upper()
        in ("ACTIVE", "INVESTIGATION REQUIRED")
    ]

    return {
        "generated_at": _now(),
        "lifecycle": {
            "incident_count": len(incidents),
            "active_count": len(active),
            "timeline_count": len(timeline),
            "timeline": timeline[:250],
        },
        "recurrence": {
            "window_days": 30,
            "pattern_count": len(recurrence),
            "patterns": recurrence[:50],
            "method": (
                "Separate incident records grouped by server/service, "
                "component and normalized message. Confirmed recurrence "
                "requires a later incident after a prior recovery/last-seen time."
            ),
        },
        "service_impact": _service_dependency_impact(incidents),
        "predictive_risk": _forecast_indicators(),
        "risk_trend": risk_trend,
        "recommendation_outcomes": {
            "records": outcomes,
            "count": len(outcomes),
            "allowed_outcomes": [
                "HELPFUL", "NOT_HELPFUL", "COMPLETED",
                "DEFERRED", "REJECTED",
            ],
        },
        "limitations": [
            "Temporal correlation and topology relationships do not prove causation.",
            "Forecast alerts are not calibrated incident probabilities.",
            "Historical lifecycle data is limited to events currently retained.",
            "Recommendation effectiveness is based on manually recorded outcomes.",
        ],
    }


def record_recommendation_outcome(
    recommendation_key,
    outcome,
    notes=None,
    recorded_by=None,
):
    key = str(recommendation_key or "").strip()[:180]
    result = str(outcome or "").strip().upper()
    allowed = {
        "HELPFUL", "NOT_HELPFUL", "COMPLETED", "DEFERRED", "REJECTED"
    }

    if not key:
        raise ValueError("recommendation_key is required.")
    if result not in allowed:
        raise ValueError("Unsupported recommendation outcome.")

    with get_connection() as connection:
        _ensure_outcome_table(connection)
        outcome_id = str(uuid.uuid4())
        connection.execute("""
            INSERT INTO operations_recommendation_outcomes (
                outcome_id, recommendation_key, outcome,
                notes, recorded_by, created_at
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, (
            outcome_id,
            key,
            result,
            str(notes or "")[:2000] or None,
            str(recorded_by or "admin")[:120],
            _now(),
        ))

    return {
        "outcome_id": outcome_id,
        "recommendation_key": key,
        "outcome": result,
        "saved": True,
    }
