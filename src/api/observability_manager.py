"""Lightweight API observability and persistent security auditing."""

import json
import re
import threading
import time
from collections import deque
from datetime import datetime, timezone

from src.api.database import get_connection

WINDOW_SECONDS = 3600
MAX_REQUESTS = 10000

_requests = deque(maxlen=MAX_REQUESTS)
_lock = threading.Lock()


def record_request(method, path, status_code, duration_ms):
    now = time.time()

    entry = {
        "timestamp": now,
        "method": str(method),
        "path": str(path),
        "status_code": int(status_code),
        "duration_ms": round(float(duration_ms), 3),
    }

    with _lock:
        _requests.append(entry)


def get_request_summary():
    """Return rolling request metrics, classified errors and endpoint diagnostics."""
    cutoff = time.time() - WINDOW_SECONDS

    with _lock:
        entries = [
            item.copy() for item in _requests
            if item["timestamp"] >= cutoff
        ]

    durations = sorted(item["duration_ms"] for item in entries)
    total = len(entries)

    client_errors = [e for e in entries if 400 <= e["status_code"] < 500]
    server_errors = [e for e in entries if e["status_code"] >= 500]

    # These responses are useful to report but are not automatically
    # evidence of infrastructure failure.
    auth_errors = [e for e in client_errors if e["status_code"] in (401, 403)]
    not_found = [e for e in client_errors if e["status_code"] == 404]
    validation_errors = [e for e in client_errors if e["status_code"] in (405, 409, 422)]
    rate_limited = [e for e in client_errors if e["status_code"] == 429]
    unexpected_client_errors = [
        e for e in client_errors
        if e["status_code"] not in (401, 403, 404, 405, 409, 422, 429)
    ]

    def rate(count):
        return round((count / total) * 100, 2) if total else 0.0

    def percentile(values, fraction):
        if not values:
            return 0.0
        index = max(0, int((len(values) * fraction) + 0.999999) - 1)
        return round(values[min(index, len(values) - 1)], 2)

    bucket_count = (WINDOW_SECONDS // 60) + 1
    first_bucket = int(cutoff // 60) * 60
    history = []

    for index in range(bucket_count):
        bucket_start = first_bucket + index * 60
        history.append({
            "timestamp": datetime.fromtimestamp(
                bucket_start, timezone.utc
            ).isoformat(),
            "requests": 0,
            "errors_4xx": 0,
            "errors_5xx": 0,
        })

    endpoint_stats = {}
    status_counts = {}

    for item in entries:
        status = item["status_code"]
        index = int((item["timestamp"] - first_bucket) // 60)

        if 0 <= index < bucket_count:
            history[index]["requests"] += 1
            if 400 <= status < 500:
                history[index]["errors_4xx"] += 1
            elif status >= 500:
                history[index]["errors_5xx"] += 1

        status_counts[str(status)] = status_counts.get(str(status), 0) + 1

        key = (item["method"], item["path"])
        stats = endpoint_stats.setdefault(key, {
            "method": item["method"],
            "path": item["path"],
            "requests": 0,
            "errors_4xx": 0,
            "errors_5xx": 0,
            "total_latency_ms": 0.0,
            "max_latency_ms": 0.0,
        })
        stats["requests"] += 1
        stats["total_latency_ms"] += item["duration_ms"]
        stats["max_latency_ms"] = max(
            stats["max_latency_ms"], item["duration_ms"]
        )
        if 400 <= status < 500:
            stats["errors_4xx"] += 1
        elif status >= 500:
            stats["errors_5xx"] += 1

    endpoints = []
    for stats in endpoint_stats.values():
        count = stats["requests"]
        endpoints.append({
            **stats,
            "average_latency_ms": round(
                stats["total_latency_ms"] / count, 2
            ),
        })

    endpoints.sort(
        key=lambda item: (
            item["errors_5xx"],
            item["errors_4xx"],
            item["requests"],
        ),
        reverse=True,
    )

    slow_endpoints = sorted(
        endpoints,
        key=lambda item: item["average_latency_ms"],
        reverse=True,
    )[:10]

    return {
        "window_seconds": WINDOW_SECONDS,
        "requests": total,
        "client_errors": len(client_errors),
        "server_errors": len(server_errors),
        "errors_4xx": len(client_errors),
        "errors_5xx": len(server_errors),
        "client_error_rate_percent": rate(len(client_errors)),
        "error_rate_percent": rate(len(client_errors) + len(server_errors)),
        "server_error_rate_percent": rate(len(server_errors)),
        "auth_errors": len(auth_errors),
        "not_found_errors": len(not_found),
        "validation_errors": len(validation_errors),
        "rate_limited_errors": len(rate_limited),
        "unexpected_client_errors": len(unexpected_client_errors),
        "unexpected_client_error_rate_percent": rate(
            len(unexpected_client_errors)
        ),
        "status_counts": status_counts,
        "endpoint_breakdown": endpoints[:20],
        "slow_endpoints": slow_endpoints,
        "average_latency_ms": round(
            sum(durations) / len(durations), 2
        ) if durations else 0.0,
        "p50_latency_ms": percentile(durations, 0.50),
        "p95_latency_ms": percentile(durations, 0.95),
        "last_request_at": datetime.fromtimestamp(
            max(item["timestamp"] for item in entries), timezone.utc
        ).isoformat() if entries else None,
        "history": history,
    }


_AUDIT_SECRET_KEY_PARTS = (
    "password", "passwd", "token", "secret", "cookie",
    "authorization", "apikey", "accesskey", "privatekey",
    "recoverycode", "csrf", "credential", "sessionid", "jwt",
)


def _sanitize_audit_value(value, depth=0):
    """Bound and redact potentially sensitive values before audit persistence."""
    if depth > 6:
        return "[TRUNCATED]"

    if isinstance(value, dict):
        sanitized = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= 100:
                sanitized["_omitted_fields"] = "[TRUNCATED]"
                break

            safe_key = str(key)[:100]
            normalized_key = re.sub(r"[^a-z0-9]", "", safe_key.lower())

            if any(part in normalized_key for part in _AUDIT_SECRET_KEY_PARTS):
                sanitized[safe_key] = "[REDACTED]"
            else:
                sanitized[safe_key] = _sanitize_audit_value(item, depth + 1)

        return sanitized

    if isinstance(value, (list, tuple)):
        items = [_sanitize_audit_value(item, depth + 1) for item in value[:50]]
        if len(value) > 50:
            items.append("[TRUNCATED]")
        return items

    if isinstance(value, str):
        return value[:2048]

    if value is None or isinstance(value, (bool, int, float)):
        return value

    return str(value)[:2048]


def record_audit_event(
    event_type,
    outcome,
    source_ip=None,
    actor=None,
    details=None,
    severity="INFO",
):
    """Persist an audit event. Never pass passwords, tokens or cookies."""

    created_at = datetime.now(timezone.utc).isoformat()
    safe_details = json.dumps(
        _sanitize_audit_value(details or {}), ensure_ascii=True
    )

    with get_connection() as connection:
        connection.execute(
            """
            INSERT INTO security_audit_events (
                event_type, outcome, severity, actor,
                source_ip, details_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                str(event_type)[:80],
                str(outcome)[:40],
                str(severity)[:20],
                str(actor)[:100] if actor else None,
                str(source_ip)[:100] if source_ip else None,
                safe_details,
                created_at,
            ),
        )


def get_audit_events(
    limit=100, event_type=None, outcome=None, severity=None, actor=None
):
    """Retrieve filtered audit events using parameterized SQL."""
    limit = max(1, min(int(limit), 200))
    clauses = []
    params = []

    for column, value in (
        ("event_type", event_type),
        ("outcome", outcome),
        ("severity", severity),
    ):
        if value and str(value).strip():
            clauses.append(f"{column} = ?")
            params.append(str(value).strip().upper())

    if actor and str(actor).strip():
        clauses.append("actor LIKE ?")
        params.append(f"%{str(actor).strip()[:100]}%")

    where = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    with get_connection() as connection:
        count = connection.execute(
            f"SELECT COUNT(*) FROM security_audit_events {where}",
            params,
        ).fetchone()[0]

        rows = connection.execute(
            f"""
            SELECT event_id, event_type, outcome, severity,
                   actor, source_ip, details_json, created_at
            FROM security_audit_events
            {where}
            ORDER BY event_id DESC
            LIMIT ?
            """,
            [*params, limit],
        ).fetchall()

    events = []
    for row in rows:
        item = dict(row)
        try:
            item["details"] = json.loads(item.pop("details_json"))
        except (TypeError, ValueError):
            item["details"] = {}
            item.pop("details_json", None)
        events.append(item)

    return {"count": count, "events": events}
