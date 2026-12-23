from src.api.network_incident_correlation import (
    find_shared_infrastructure_failures,
)


def make_incident(
    gateway="192.168.1.1",
    gateway_status="UNREACHABLE",
    hostname="example.com",
    dns_status="FAILED",
    component="Network Gateway",
):
    return {
        "component": component,
        "_network_evidence": {
            "diagnostic_sample": {
                "gateway": gateway,
                "gateway_status": gateway_status,
                "dns_hostname": hostname,
                "dns_status": dns_status,
            }
        }
    }


def test_matches_same_unreachable_gateway():
    first = make_incident()
    second = make_incident()

    matches = find_shared_infrastructure_failures(first, second)

    assert any(item["type"] == "SHARED_GATEWAY" for item in matches)


def test_matches_same_failed_dns_hostname():
    first = make_incident(component="Network DNS")
    second = make_incident(component="Network DNS")

    matches = find_shared_infrastructure_failures(first, second)

    assert any(item["type"] == "SHARED_DNS_HOSTNAME" for item in matches)


def test_does_not_match_different_gateways():
    first = make_incident(gateway="192.168.1.1")
    second = make_incident(gateway="192.168.1.2")

    matches = find_shared_infrastructure_failures(first, second)

    assert not any(item["type"] == "SHARED_GATEWAY" for item in matches)


def test_does_not_match_different_dns_hostnames():
    first = make_incident(
        component="Network DNS",
        hostname="example.com",
    )
    second = make_incident(
        component="Network DNS",
        hostname="google.com",
    )

    matches = find_shared_infrastructure_failures(first, second)

    assert not any(item["type"] == "SHARED_DNS_HOSTNAME" for item in matches)


def test_does_not_match_healthy_gateway():
    first = make_incident(gateway_status="HEALTHY")
    second = make_incident(gateway_status="UNREACHABLE")

    matches = find_shared_infrastructure_failures(first, second)

    assert not any(item["type"] == "SHARED_GATEWAY" for item in matches)


def test_dns_hostname_matching_is_case_insensitive():
    first = make_incident(
        component="Network DNS",
        gateway_status="HEALTHY",
        hostname="Example.COM",
    )
    second = make_incident(
        component="Network DNS",
        gateway_status="HEALTHY",
        hostname="example.com.",
    )

    matches = find_shared_infrastructure_failures(first, second)

    assert any(item["type"] == "SHARED_DNS_HOSTNAME" for item in matches)


from contextlib import nullcontext
from unittest.mock import patch

from src.api.network_incident_correlation import correlate_network_incidents


def make_full_incident(
    incident_id,
    server_id,
    component,
    timestamp,
):
    return {
        "incident_id": incident_id,
        "server_id": server_id,
        "hostname": server_id,
        "component": component,
        "severity": "CRITICAL",
        "first_observed": timestamp,
    }


def run_correlation(incidents, samples):
    def fake_collect(connection, incident):
        return {
            "diagnostic_sample": samples.get(
                incident["incident_id"], {}
            )
        }

    with patch(
        "src.api.network_incident_correlation.get_connection",
        return_value=nullcontext(object()),
    ), patch(
        "src.api.network_incident_correlation.collect_network_evidence",
        side_effect=fake_collect,
    ):
        return correlate_network_incidents(incidents)


def test_full_correlation_matches_shared_gateway():
    incidents = [
        make_full_incident(
            "gateway-1", "server-1", "Network Gateway",
            "2026-12-19T10:00:00+00:00",
        ),
        make_full_incident(
            "gateway-2", "server-2", "Network Gateway",
            "2026-12-19T10:05:00+00:00",
        ),
    ]

    sample = {
        "gateway": "192.168.1.1",
        "gateway_status": "UNREACHABLE",
    }

    result = run_correlation(
        incidents,
        {"gateway-1": sample, "gateway-2": sample},
    )

    assert any(
        item["rule"] == "CROSS_SERVER_SHARED_NETWORK_INFRASTRUCTURE"
        for item in result["correlations"]
    )


def test_full_correlation_matches_shared_dns():
    incidents = [
        make_full_incident(
            "dns-1", "server-1", "Network DNS",
            "2026-12-19T10:00:00+00:00",
        ),
        make_full_incident(
            "dns-2", "server-2", "Network DNS",
            "2026-12-19T10:05:00+00:00",
        ),
    ]

    sample = {
        "dns_hostname": "example.com",
        "dns_status": "FAILED",
    }

    result = run_correlation(
        incidents,
        {"dns-1": sample, "dns-2": sample},
    )

    assert any(
        item["rule"] == "CROSS_SERVER_SHARED_NETWORK_INFRASTRUCTURE"
        for item in result["correlations"]
    )


def test_full_correlation_rejects_different_gateways():
    incidents = [
        make_full_incident(
            "gateway-1", "server-1", "Network Gateway",
            "2026-12-19T10:00:00+00:00",
        ),
        make_full_incident(
            "gateway-2", "server-2", "Network Gateway",
            "2026-12-19T10:05:00+00:00",
        ),
    ]

    result = run_correlation(
        incidents,
        {
            "gateway-1": {
                "gateway": "192.168.1.1",
                "gateway_status": "UNREACHABLE",
            },
            "gateway-2": {
                "gateway": "192.168.1.2",
                "gateway_status": "UNREACHABLE",
            },
        },
    )

    assert not any(
        item["rule"] == "CROSS_SERVER_SHARED_NETWORK_INFRASTRUCTURE"
        for item in result["correlations"]
    )


def test_full_correlation_rejects_incidents_outside_window():
    incidents = [
        make_full_incident(
            "gateway-1", "server-1", "Network Gateway",
            "2026-12-19T10:00:00+00:00",
        ),
        make_full_incident(
            "gateway-2", "server-2", "Network Gateway",
            "2026-12-19T10:16:00+00:00",
        ),
    ]

    sample = {
        "gateway": "192.168.1.1",
        "gateway_status": "UNREACHABLE",
    }

    result = run_correlation(
        incidents,
        {"gateway-1": sample, "gateway-2": sample},
    )

    assert not any(
        item["rule"] == "CROSS_SERVER_SHARED_NETWORK_INFRASTRUCTURE"
        for item in result["correlations"]
    )


def test_full_correlation_preserves_same_server_rule():
    incidents = [
        make_full_incident(
            "gateway-1", "server-1", "Network Gateway",
            "2026-12-19T10:00:00+00:00",
        ),
        make_full_incident(
            "dns-1", "server-1", "Network DNS",
            "2026-12-19T10:05:00+00:00",
        ),
    ]

    result = run_correlation(incidents, {})

    assert any(
        item["rule"] == "NETWORK_DIAGNOSTIC_COMBINATION"
        for item in result["correlations"]
    )
