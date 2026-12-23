
from src.api.operations_intelligence_manager import (
    calculate_risk_score,
    normalize_pattern_key,
)


def test_operations_risk_score_is_bounded_and_explainable():
    incidents = [
        {"severity": "CRITICAL", "server_id": "server-1", "source": "server"},
        {"severity": "HIGH", "server_id": "server-2", "source": "container"},
        {"severity": "HIGH", "server_id": "server-1", "source": "service"},
    ]
    forecasts = [
        {"severity": "CRITICAL"},
        {"severity": "MEDIUM"},
    ]

    result = calculate_risk_score(incidents, forecasts)

    assert 0 <= result["score"] <= 100
    assert result["level"] in {"LOW", "ELEVATED", "HIGH", "CRITICAL"}
    assert len(result["factors"]) == 4
    assert sum(item["points"] for item in result["factors"]) == result["score"]
    assert result["method"] == "DETERMINISTIC_WEIGHTED_EVIDENCE"


def test_operations_risk_score_is_zero_without_signals():
    result = calculate_risk_score([], [])

    assert result["score"] == 0
    assert result["level"] == "LOW"


def test_recurring_pattern_normalizes_volatile_ids_and_addresses():
    first = normalize_pattern_key(
        "Network Gateway",
        "Gateway 10.0.0.1 failed for incident 12345678-abcd-1234-abcd-123456789012",
    )
    second = normalize_pattern_key(
        "Network Gateway",
        "Gateway 10.0.0.2 failed for incident 87654321-abcd-1234-abcd-123456789012",
    )

    assert first == second


def test_active_server_availability_incident_gets_recommendation():
    from src.api.operations_intelligence_manager import _recommendations

    incident = {
        "id": "offline-1",
        "source": "server",
        "component": "Availability",
        "severity": "CRITICAL",
        "status": "ACTIVE",
        "message": "Server Ubuntu is OFFLINE. Last heartbeat missing.",
    }

    result = _recommendations([incident], [])

    assert len(result) == 1
    assert result[0]["priority"] == "CRITICAL"
    assert "availability" in result[0]["title"].lower()
    assert result[0]["execution"] == "MANUAL_APPROVAL_REQUIRED"


def test_unclassified_active_incident_gets_generic_recommendation():
    from src.api.operations_intelligence_manager import _recommendations

    incident = {
        "id": "unknown-1",
        "source": "server",
        "component": "Unknown Component",
        "severity": "HIGH",
        "status": "ACTIVE",
        "message": "Unexpected operational condition.",
    }

    result = _recommendations([incident], [])

    assert len(result) == 1
    assert result[0]["steps"]


def test_recurring_patterns_exclude_recovery_notifications():
    from src.api.operations_intelligence_manager import _recurring_patterns

    incidents = [
        {
            "id": "failure-1",
            "source": "server",
            "component": "Network DOWNLOAD",
            "message": "Network DOWNLOAD traffic spike detected.",
            "status": "RECOVERED",
            "first_observed": "2026-12-19T10:00:00+00:00",
            "last_observed": "2026-12-19T10:05:00+00:00",
            "hostname": "server-a",
        },
        {
            "id": "recovery-1",
            "source": "server",
            "component": "Network DOWNLOAD",
            "message": "Network DOWNLOAD traffic returned to normal.",
            "status": "RECOVERED",
            "first_observed": "2026-12-19T10:05:00+00:00",
            "last_observed": "2026-12-19T10:06:00+00:00",
            "hostname": "server-a",
        },
    ]

    assert _recurring_patterns(incidents) == []


def test_recurring_patterns_report_active_and_historical_counts():
    from src.api.operations_intelligence_manager import _recurring_patterns

    incidents = [
        {
            "id": "failure-1",
            "source": "server",
            "component": "Network Gateway",
            "message": "Gateway connectivity failure detected.",
            "status": "RECOVERED",
            "first_observed": "2026-12-19T10:00:00+00:00",
            "last_observed": "2026-12-19T10:05:00+00:00",
            "hostname": "server-a",
        },
        {
            "id": "failure-2",
            "source": "server",
            "component": "Network Gateway",
            "message": "Gateway connectivity failure detected.",
            "status": "ACTIVE",
            "first_observed": "2026-12-20T10:00:00+00:00",
            "last_observed": "2026-12-20T10:05:00+00:00",
            "hostname": "server-a",
        },
    ]

    result = _recurring_patterns(incidents)

    assert len(result) == 1
    assert result[0]["recurrence_count"] == 2
    assert result[0]["active_count"] == 1
    assert result[0]["historical_count"] == 1
    assert result[0]["state"] == "ACTIVE"
    assert result[0]["first_seen"] is not None
    assert result[0]["last_seen"] is not None


def test_risk_factor_caps_never_exceed_total_maximum():
    incidents = [
        {
            "severity": "CRITICAL",
            "server_id": f"server-{index}",
            "source": "service" if index % 2 else "server",
        }
        for index in range(30)
    ]
    forecasts = [
        {"severity": "CRITICAL"}
        for _ in range(30)
    ]

    result = calculate_risk_score(incidents, forecasts)

    assert result["score"] == 100
    assert result["maximum_possible_score"] == 100
    assert sum(factor["points"] for factor in result["factors"]) == 100


def test_topology_volume_does_not_dominate_probable_cause_score():
    from src.api.operations_intelligence_manager import _rank_probable_causes

    incidents = [{
        "id": "incident-1",
        "server_id": "server-1",
        "hostname": "server-a",
        "component": "Network",
        "severity": "CRITICAL",
    }]

    nodes = [{"id": "server-node", "server_id": "server-1"}]

    one_edge = {
        "nodes": nodes,
        "edges": [{"source": "server-node", "target": "component-1"}],
    }

    many_edges = {
        "nodes": nodes,
        "edges": [
            {"source": "server-node", "target": f"component-{index}"}
            for index in range(100)
        ],
    }

    first = _rank_probable_causes(incidents, [], one_edge)
    second = _rank_probable_causes(incidents, [], many_edges)

    assert first[0]["score"] == second[0]["score"]
    assert "not proof of causation" in second[0]["evidence"][-1]


def test_v3_deduplication_preserves_original_incident_records():
    from src.api.operations_intelligence_manager import _deduplication_intelligence

    incidents = [
        {
            "id": "server-incident-1",
            "source": "server",
            "server_id": "server-1",
            "hostname": "host-a",
            "component": "Network Gateway",
            "message": "Gateway 10.0.0.1 connectivity failure.",
        },
        {
            "id": "container-incident-1",
            "source": "container",
            "server_id": "server-1",
            "hostname": "host-a",
            "component": "Network Gateway",
            "message": "Gateway 10.0.0.2 connectivity failure.",
        },
    ]

    result = _deduplication_intelligence(incidents)

    assert result["candidate_count"] == 1
    assert result["records_preserved"] is True
    assert set(result["candidates"][0]["incident_ids"]) == {
        "server-incident-1", "container-incident-1"
    }


def test_v3_deduplication_does_not_group_different_servers():
    from src.api.operations_intelligence_manager import _deduplication_intelligence

    incidents = [
        {
            "id": "incident-a",
            "source": "server",
            "server_id": "server-a",
            "component": "CPU",
            "message": "CPU usage exceeded 95 percent.",
        },
        {
            "id": "incident-b",
            "source": "container",
            "server_id": "server-b",
            "component": "CPU",
            "message": "CPU usage exceeded 90 percent.",
        },
    ]

    assert _deduplication_intelligence(incidents)["candidate_count"] == 0


def test_v3_investigation_groups_same_server_incidents():
    from src.api.operations_intelligence_manager import _investigation_groups

    incidents = [
        {
            "id": "incident-a",
            "server_id": "server-1",
            "hostname": "host-a",
            "source": "server",
            "component": "CPU",
            "severity": "CRITICAL",
        },
        {
            "id": "incident-b",
            "server_id": "server-1",
            "hostname": "host-a",
            "source": "container",
            "component": "Memory",
            "severity": "HIGH",
        },
    ]

    result = _investigation_groups(incidents)

    assert len(result) == 1
    assert result[0]["incident_count"] == 2
    assert set(result[0]["incident_ids"]) == {"incident-a", "incident-b"}
    assert "does not establish causation" in result[0]["interpretation"]


def test_v3_investigation_groups_keep_servers_separate():
    from src.api.operations_intelligence_manager import _investigation_groups

    incidents = [
        {
            "id": "incident-a", "server_id": "server-a",
            "source": "server", "component": "CPU", "severity": "HIGH",
        },
        {
            "id": "incident-b", "server_id": "server-b",
            "source": "server", "component": "Memory", "severity": "HIGH",
        },
    ]

    assert _investigation_groups(incidents) == []


def test_v3_recovery_intelligence_calculates_durations():
    from src.api.operations_intelligence_manager import _recovery_intelligence

    incidents = [
        {
            "id": "recovered-1",
            "status": "RECOVERED",
            "first_observed": "2026-12-20T10:00:00+00:00",
            "resolved_at": "2026-12-20T10:30:00+00:00",
        },
        {
            "id": "active-1",
            "status": "ACTIVE",
            "first_observed": "2026-12-20T10:00:00+00:00",
        },
    ]

    result = _recovery_intelligence(incidents)

    assert result["recovered_incidents"] == 1
    assert result["measurable_recoveries"] == 1
    assert result["average_recovery_minutes"] == 30
    assert result["longest_recovery_minutes"] == 30


def test_v3_recovery_intelligence_handles_missing_timestamps():
    from src.api.operations_intelligence_manager import _recovery_intelligence

    result = _recovery_intelligence([
        {"id": "recovered-1", "status": "RECOVERED"}
    ])

    assert result["recovered_incidents"] == 1
    assert result["measurable_recoveries"] == 0
    assert result["average_recovery_minutes"] is None
