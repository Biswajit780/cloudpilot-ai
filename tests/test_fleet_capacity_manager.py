from datetime import datetime, timezone

from src.api.fleet_capacity_manager import (
    build_fleet_capacity_intelligence,
    _resource_forecast,
)


NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


def server(server_id="node-a"):
    return {
        "server_id": server_id,
        "hostname": server_id,
        "agent_health": "ONLINE",
    }


def sample(timestamp, cpu=30, memory=40, disk=50):
    return {
        "timestamp": timestamp,
        "cpu_usage": cpu,
        "memory_usage": memory,
        "disk_usage": disk,
    }


def test_empty_history_is_unknown_not_zero():
    result = build_fleet_capacity_intelligence(
        [server()], {}, now=NOW
    )
    assert result["summary"]["unknown"] == 1
    assert result["servers"][0]["resources"]["cpu"]["current"] is None


def test_latest_metrics_and_fleet_averages():
    history = [
        sample("2026-12-20T10:00:00+00:00", 30, 40, 50),
        sample("2026-12-20T11:00:00+00:00", 40, 50, 60),
    ]
    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    item = result["servers"][0]
    assert item["resources"]["cpu"]["current"] == 40
    assert result["summary"]["resource_averages"]["cpu"] == 40


def test_critical_pressure_is_detected():
    history = [sample("2026-12-20T11:59:30+00:00", 95, 40, 50)]
    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    assert result["summary"]["critical"] == 1
    assert result["capacity_risks"][0]["pressure"][0]["severity"] == "CRITICAL"


def test_warning_pressure_is_detected():
    history = [sample("2026-12-20T11:00:00+00:00", 82, 40, 50)]
    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    assert result["summary"]["degraded"] == 1


def test_forecast_requires_six_samples_and_one_hour():
    history = [
        sample(f"2026-12-20T11:{minute:02d}:00+00:00", 40 + minute / 10)
        for minute in (0, 10, 20, 30, 40)
    ]
    forecast = _resource_forecast(history, "cpu_usage")
    assert forecast["status"] == "INSUFFICIENT_DATA"


def test_forecast_detects_upward_trend():
    history = [
        sample(f"2026-12-20T{hour:02d}:00:00+00:00", 55 + (hour - 8) * 5)
        for hour in (8, 9, 10, 11, 12, 13)
    ]
    forecast = _resource_forecast(history, "cpu_usage")
    assert forecast["sample_count"] == 6
    assert forecast["status"] == "PROJECTED_CRITICAL"
    assert forecast["hours_to_critical"] is not None


def test_forecast_detects_no_upward_trend():
    history = [
        sample(f"2026-12-20T{hour:02d}:00:00+00:00", 40)
        for hour in (8, 9, 10, 11, 12, 13)
    ]
    forecast = _resource_forecast(history, "cpu_usage")
    assert forecast["status"] == "NO_UPWARD_TREND"


def test_underutilization_requires_sustained_samples():
    history = [
        sample(f"2026-12-20T{hour:02d}:00:00+00:00", 10, 20, 30)
        for hour in (6, 7, 8, 9, 10, 11)
    ]
    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    assert result["summary"]["underutilization_candidates"] == 1


def test_offline_health_is_reported_separately_from_resource_health():
    offline = server()
    offline["agent_health"] = "OFFLINE"
    history = [sample("2026-12-20T11:00:00+00:00", 20, 30, 40)]
    result = build_fleet_capacity_intelligence(
        [offline], {"node-a": history}, now=NOW
    )
    assert result["servers"][0]["agent_health"] == "OFFLINE"
    assert result["servers"][0]["health"] == "HEALTHY"


def test_metric_freshness_distinguishes_fresh_and_stale():
    fresh = [sample("2026-12-20T11:59:30+00:00")]
    stale = [sample("2026-12-20T11:00:00+00:00")]

    result = build_fleet_capacity_intelligence(
        [server("fresh"), server("stale")],
        {"fresh": fresh, "stale": stale},
        now=NOW,
    )

    by_id = {item["server_id"]: item for item in result["servers"]}
    assert by_id["fresh"]["metric_freshness"] == "FRESH"
    assert by_id["stale"]["metric_freshness"] == "STALE"


def test_offline_agent_reduces_combined_fleet_score():
    offline = server()
    offline["agent_health"] = "OFFLINE"

    result = build_fleet_capacity_intelligence(
        [offline],
        {"node-a": [sample("2026-12-20T11:59:30+00:00", 20, 30, 40)]},
        now=NOW,
    )

    summary = result["summary"]
    assert summary["offline_agents"] == 1
    assert summary["availability_score"] == 0
    assert summary["combined_fleet_health_score"] == 49
    assert summary["fleet_status"] == "DEGRADED"


def test_online_agent_contributes_to_combined_fleet_score():
    result = build_fleet_capacity_intelligence(
        [server()],
        {"node-a": [sample("2026-12-20T11:59:30+00:00", 20, 30, 40)]},
        now=NOW,
    )

    summary = result["summary"]
    assert summary["online_agents"] == 1
    assert summary["availability_score"] == 100
    assert summary["combined_fleet_health_score"] == 79


def test_historical_pressure_counts_warning_and_critical_samples():
    history = [
        sample("2026-12-20T10:00:00+00:00", 82, 40, 50),
        sample("2026-12-20T11:00:00+00:00", 95, 40, 50),
        sample("2026-12-20T11:59:30+00:00", 30, 40, 50),
    ]

    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )

    item = result["servers"][0]
    assert item["historical_warning_samples"] == 1
    assert item["historical_critical_samples"] == 1


def test_forecast_reports_high_trend_quality():
    history = [
        sample(
            f"2026-12-20T{hour:02d}:00:00+00:00",
            30 + (hour - 1) * 3,
        )
        for hour in range(1, 13)
    ]

    forecast = _resource_forecast(history, "cpu_usage")

    assert forecast["sample_count"] == 12
    assert forecast["r_squared"] >= 0.80
    assert forecast["confidence"] == "HIGH"



def test_stale_metrics_preserve_historical_health_but_current_health_is_stale():
    history = [sample("2026-12-20T11:00:00+00:00", 20, 30, 40)]
    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    item = result["servers"][0]
    assert item["historical_resource_health"] == "HEALTHY"
    assert item["health"] == "HEALTHY"
    assert item["current_health"] == "STALE"


def test_fresh_critical_metrics_remain_currently_critical():
    history = [sample("2026-12-20T11:59:30+00:00", 95, 40, 50)]
    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    item = result["servers"][0]
    assert item["current_health"] == "CRITICAL"
    assert len(result["capacity_risks"]) == 1


def test_stale_metrics_are_excluded_from_current_resource_score():
    fresh = server("fresh")
    stale = server("stale")
    stale["agent_health"] = "OFFLINE"

    result = build_fleet_capacity_intelligence(
        [fresh, stale],
        {
            "fresh": [sample("2026-12-20T11:59:30+00:00", 20, 30, 40)],
            "stale": [sample("2026-12-20T11:00:00+00:00", 90, 90, 90)],
        },
        now=NOW,
    )
    summary = result["summary"]
    assert summary["current_resource_health_score"] == 70
    assert summary["current_resource_averages"]["cpu"] == 20
    assert summary["fresh_resource_observations"] == 3


def test_weak_regression_fit_suppresses_time_to_critical():
    history = [
        sample(
            f"2026-12-20T{hour:02d}:00:00+00:00",
            value,
        )
        for hour, value in zip(
            range(8, 14),
            [30, 65, 35, 70, 40, 75],
        )
    ]
    forecast = _resource_forecast(history, "cpu_usage")
    assert forecast["trend_direction"] == "RISING"
    assert forecast["status"] == "UNRELIABLE_TREND"
    assert forecast["hours_to_critical"] is None
    assert forecast["r_squared"] < 0.50


def test_forecast_reports_rising_stable_and_falling_directions():
    rising = [
        sample(f"2026-12-20T{hour:02d}:00:00+00:00", 30 + (hour - 8) * 5)
        for hour in range(8, 14)
    ]
    stable = [
        sample(f"2026-12-20T{hour:02d}:00:00+00:00", 40)
        for hour in range(8, 14)
    ]
    falling = [
        sample(f"2026-12-20T{hour:02d}:00:00+00:00", 70 - (hour - 8) * 5)
        for hour in range(8, 14)
    ]
    assert _resource_forecast(rising, "cpu_usage")["trend_direction"] == "RISING"
    assert _resource_forecast(stable, "cpu_usage")["trend_direction"] == "STABLE"
    assert _resource_forecast(falling, "cpu_usage")["trend_direction"] == "FALLING"


def test_investigation_queue_prioritizes_offline_stale_server():
    offline = server("offline-node")
    offline["agent_health"] = "OFFLINE"
    online = server("online-node")

    result = build_fleet_capacity_intelligence(
        [online, offline],
        {
            "online-node": [sample("2026-12-20T11:59:30+00:00", 30, 40, 50)],
            "offline-node": [sample("2026-12-20T11:00:00+00:00", 30, 40, 50)],
        },
        now=NOW,
    )
    queue = result["investigation_queue"]
    assert queue[0]["server_id"] == "offline-node"
    assert queue[0]["priority_score"] == 70
    assert result["summary"]["servers_requiring_investigation"] == 1


def test_stale_historical_pressure_is_not_reported_as_current_capacity_risk():
    history = [sample("2026-12-20T11:00:00+00:00", 95, 40, 50)]
    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    assert result["servers"][0]["historical_resource_health"] == "CRITICAL"
    assert result["servers"][0]["current_health"] == "STALE"
    assert result["capacity_risks"] == []



def test_v41_stale_growth_trends_are_separated_from_current_growth():
    offline = server("stale-node")
    offline["agent_health"] = "OFFLINE"
    history = [
        sample(
            f"2026-12-20T{hour:02d}:00:00+00:00",
            40 + (hour - 6) * 5,
            30 + (hour - 6) * 2,
            20,
        )
        for hour in range(6, 11)
    ]

    result = build_fleet_capacity_intelligence(
        [offline], {"stale-node": history}, now=NOW
    )
    v4 = result["capacity_v4"]

    assert v4["growth_trends"] == []
    assert len(v4["historical_growth_trends"]) >= 1
    assert all(
        item["metric_freshness"] == "STALE"
        for item in v4["historical_growth_trends"]
    )
    assert v4["fleet_demand"]["cpu"]["contributing_servers"] == 0


def test_v41_fresh_low_confidence_growth_remains_visible_without_projection():
    history = [
        sample(
            f"2026-12-20T{hour:02d}:00:00+00:00",
            value,
        )
        for hour, value in zip(
            range(8, 14),
            [30, 65, 35, 70, 40, 75],
        )
    ]

    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    v4 = result["capacity_v4"]

    cpu = next(
        item for item in v4["growth_trends"]
        if item["resource"] == "cpu"
    )
    assert cpu["metric_freshness"] == "FRESH"
    assert cpu["trend_direction"] == "RISING"
    assert cpu["r_squared"] < 0.50
    assert cpu["projected_24h"] is None
    assert cpu["projected_7d"] is None


def test_v41_response_exposes_historical_growth_collection():
    result = build_fleet_capacity_intelligence(
        [server()], {}, now=NOW
    )
    v4 = result["capacity_v4"]

    assert "growth_trends" in v4
    assert "historical_growth_trends" in v4
    assert v4["historical_growth_trends"] == []


def test_v4_fleet_demand_uses_fresh_reliable_trends():
    history = [
        sample(
            f"2026-12-20T{hour:02d}:00:00+00:00",
            40 + (hour - 8) * 5,
            30 + (hour - 8) * 2,
            20,
        )
        for hour in range(8, 14)
    ]
    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    demand = result["capacity_v4"]["fleet_demand"]

    assert demand["cpu"]["contributing_servers"] == 1
    assert demand["cpu"]["projected_average_24h"] is not None
    assert demand["cpu"]["projected_average_7d"] is not None
    assert demand["cpu"]["trend_quality"] == "ESTIMATED_FROM_RELIABLE_SERVER_TRENDS"


def test_v4_stale_metrics_do_not_contribute_to_fleet_projection():
    offline = server("stale-node")
    offline["agent_health"] = "OFFLINE"
    history = [
        sample(
            f"2026-12-20T{hour:02d}:00:00+00:00",
            40 + (hour - 8) * 5,
        )
        for hour in range(8, 13)
    ]
    result = build_fleet_capacity_intelligence(
        [offline], {"stale-node": history}, now=NOW
    )
    demand = result["capacity_v4"]["fleet_demand"]

    assert demand["cpu"]["contributing_servers"] == 0
    assert demand["cpu"]["projected_average_24h"] is None


def test_v4_current_critical_pressure_creates_exhaustion_warning():
    result = build_fleet_capacity_intelligence(
        [server()],
        {"node-a": [sample("2026-12-20T11:59:30+00:00", 95, 40, 50)]},
        now=NOW,
    )
    warnings = result["capacity_v4"]["exhaustion_warnings"]

    assert any(
        item["resource"] == "cpu"
        and item["severity"] == "CRITICAL"
        and item["evidence"] == "CURRENT_MEASUREMENT"
        for item in warnings
    )


def test_v4_weak_forecast_does_not_create_forecast_exhaustion_warning():
    history = [
        sample(
            f"2026-12-20T{hour:02d}:00:00+00:00",
            value,
        )
        for hour, value in zip(
            range(8, 14),
            [30, 65, 35, 70, 40, 75],
        )
    ]
    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    warnings = result["capacity_v4"]["exhaustion_warnings"]

    assert not any(
        item["severity"] == "FORECAST"
        and item["resource"] == "cpu"
        for item in warnings
    )


def test_v4_combined_score_uses_current_fresh_resource_score():
    fresh = server("fresh")
    stale = server("stale")
    stale["agent_health"] = "OFFLINE"

    result = build_fleet_capacity_intelligence(
        [fresh, stale],
        {
            "fresh": [sample("2026-12-20T11:59:30+00:00", 20, 30, 40)],
            "stale": [sample("2026-12-20T11:00:00+00:00", 90, 90, 90)],
        },
        now=NOW,
    )
    summary = result["summary"]

    expected = round(
        summary["current_resource_health_score"] * 0.70
        + summary["availability_score"] * 0.30,
        1,
    )
    assert summary["combined_fleet_health_score"] == expected


def test_v4_stale_server_receives_telemetry_recommendation():
    offline = server("offline-node")
    offline["agent_health"] = "OFFLINE"

    result = build_fleet_capacity_intelligence(
        [offline],
        {"offline-node": [sample("2026-12-20T11:00:00+00:00")]},
        now=NOW,
    )
    recommendations = result["capacity_v4"]["recommendations"]

    assert any(
        item["server_id"] == "offline-node"
        and item["evidence"] == "TELEMETRY_FRESHNESS"
        for item in recommendations
    )




def test_v5_adds_headroom_and_30_day_forecasts_for_fresh_server():
    history = [
        sample("2026-12-20T10:59:00+00:00", 40, 45, 50),
        sample("2026-12-20T11:11:00+00:00", 41, 46, 50),
        sample("2026-12-20T11:23:00+00:00", 42, 47, 50),
        sample("2026-12-20T11:35:00+00:00", 43, 48, 50),
        sample("2026-12-20T11:47:00+00:00", 44, 49, 50),
        sample("2026-12-20T11:59:30+00:00", 45, 50, 50),
    ]

    result = build_fleet_capacity_intelligence(
        [server()], {"node-a": history}, now=NOW
    )
    v5 = result["capacity_v5"]

    cpu = next(
        item for item in v5["server_forecasts"]
        if item["resource"] == "cpu"
    )
    cpu_headroom = next(
        item for item in v5["headroom"]
        if item["resource"] == "cpu"
    )

    assert cpu["reliable"] is True
    assert cpu["projections"]["30d"] is not None
    assert cpu_headroom["current"] == 45
    assert cpu_headroom["remaining_to_warning"] == 35
    assert cpu_headroom["remaining_to_critical"] == 45
    assert cpu_headroom["remaining_to_full"] == 55


def test_v5_excludes_stale_server_from_current_headroom_and_forecasts():
    offline = server("stale-v5")
    offline["agent_health"] = "OFFLINE"

    history = [
        sample(f"2026-12-20T{hour:02d}:00:00+00:00", 30 + hour, 40, 50)
        for hour in range(6, 11)
    ]

    result = build_fleet_capacity_intelligence(
        [offline], {"stale-v5": history}, now=NOW
    )
    v5 = result["capacity_v5"]

    assert v5["headroom"] == []
    assert v5["server_forecasts"] == []
    assert v5["fleet_forecasts"]["cpu"]["contributing_servers"] == 0


def test_v5_response_contains_planning_and_accuracy_sections():
    result = build_fleet_capacity_intelligence(
        [server()], {}, now=NOW
    )
    v5 = result["capacity_v5"]

    assert "fleet_forecasts" in v5
    assert "headroom" in v5
    assert "server_forecasts" in v5
    assert "recommendations" in v5
    assert "methodology" in v5
    assert "cost" in v5["methodology"]



def test_v5_stable_and_falling_trends_do_not_generate_projections():
    histories = {
        "stable": [
            sample(f"2026-12-20T{hour:02d}:{minute:02d}:00+00:00", 45, 45, 50)
            for hour, minute in [
                (10, 59), (11, 11), (11, 23),
                (11, 35), (11, 47), (11, 59),
            ]
        ],
        "falling": [
            sample(f"2026-12-20T{hour:02d}:{minute:02d}:00+00:00", cpu, 45, 50)
            for (hour, minute), cpu in zip(
                [
                    (10, 59), (11, 11), (11, 23),
                    (11, 35), (11, 47), (11, 59),
                ],
                [50, 49, 48, 47, 46, 45],
            )
        ],
    }

    for label, history in histories.items():
        result = build_fleet_capacity_intelligence(
            [server()], {"node-a": history}, now=NOW
        )
        v5 = result["capacity_v5"]

        cpu = next(
            item for item in v5["server_forecasts"]
            if item["resource"] == "cpu"
        )

        assert cpu["reliable"] is False, label
        assert cpu["projections"] == {
            "24h": None,
            "7d": None,
            "30d": None,
        }, label

        assert v5["fleet_forecasts"]["cpu"]["contributing_servers"] == 0
        assert not any(
            item.get("evidence") == "30_DAY_TREND_ESTIMATE"
            and item.get("resource") == "cpu"
            for item in v5["recommendations"]
        ), label


def test_v4_response_contains_all_intelligence_sections():
    result = build_fleet_capacity_intelligence(
        [server()], {}, now=NOW
    )
    v4 = result["capacity_v4"]

    assert "fleet_demand" in v4
    assert "growth_trends" in v4
    assert "exhaustion_warnings" in v4
    assert "recommendations" in v4
    assert "prioritized_risks" in v4
    assert "methodology" in v4
