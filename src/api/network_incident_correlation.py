import re
from datetime import datetime, timezone

from src.api.database import get_connection


NETWORK_WINDOW_MINUTES = 15
NETWORK_HEALTH_COMPONENTS = {
    "Network Gateway",
    "Network Packet Loss",
    "Network Latency",
    "Network DNS",
}


def parse_time(value):
    if not value:
        return None

    try:
        parsed = datetime.fromisoformat(
            value.replace("Z", "+00:00")
        )

        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)

        return parsed.astimezone(timezone.utc)
    except (TypeError, ValueError):
        return None


def traffic_component(component):
    match = re.match(
        r"^Network (UPLOAD|DOWNLOAD) - (.+)$",
        component or "",
        re.IGNORECASE,
    )

    if not match:
        return None

    return {
        "direction": match.group(1).upper(),
        "interface": match.group(2),
    }


def find_shared_infrastructure_failures(first, second):
    """Match independently observed gateway or DNS failures."""

    first_sample = first.get("_network_evidence", {}).get(
        "diagnostic_sample", {}
    )
    second_sample = second.get("_network_evidence", {}).get(
        "diagnostic_sample", {}
    )

    matches = []

    first_gateway = (first_sample.get("gateway") or "").strip()
    second_gateway = (second_sample.get("gateway") or "").strip()

    if (
        first_gateway
        and first_gateway == second_gateway
        and first_sample.get("gateway_status") == "UNREACHABLE"
        and second_sample.get("gateway_status") == "UNREACHABLE"
        and first.get("component") == "Network Gateway"
        and second.get("component") == "Network Gateway"
    ):
        matches.append({
            "type": "SHARED_GATEWAY",
            "gateway": first_gateway,
            "status": "UNREACHABLE",
        })

    first_hostname = (
        first_sample.get("dns_hostname") or ""
    ).strip().lower().rstrip(".")
    second_hostname = (
        second_sample.get("dns_hostname") or ""
    ).strip().lower().rstrip(".")

    if (
        first_hostname
        and first_hostname == second_hostname
        and first_sample.get("dns_status") == "FAILED"
        and second_sample.get("dns_status") == "FAILED"
        and first.get("component") == "Network DNS"
        and second.get("component") == "Network DNS"
    ):
        matches.append({
            "type": "SHARED_DNS_HOSTNAME",
            "hostname": first_hostname,
            "status": "FAILED",
        })

    return matches


def collect_network_evidence(connection, incident):
    """Collect the nearest stored traffic and diagnostic samples."""

    incident_time = parse_time(incident.get("first_observed"))

    if incident_time is None:
        return {}

    evidence = {}
    traffic = traffic_component(incident.get("component"))

    if traffic:
        rows = connection.execute("""
            SELECT timestamp, download_mbps, upload_mbps
            FROM server_network_traffic
            WHERE server_id = ?
              AND interface_name = ?
            ORDER BY traffic_id DESC
            LIMIT 100
        """, (
            incident["server_id"],
            traffic["interface"],
        )).fetchall()

        nearest = None
        nearest_difference = None

        for row in rows:
            sample_time = parse_time(row["timestamp"])

            if sample_time is None:
                continue

            difference = abs(
                (sample_time - incident_time).total_seconds()
            )

            if difference > NETWORK_WINDOW_MINUTES * 60:
                continue

            if nearest_difference is None or difference < nearest_difference:
                nearest = dict(row)
                nearest_difference = difference

        if nearest:
            field = (
                "upload_mbps"
                if traffic["direction"] == "UPLOAD"
                else "download_mbps"
            )

            evidence["traffic_sample"] = {
                "timestamp": nearest["timestamp"],
                "interface": traffic["interface"],
                "direction": traffic["direction"],
                "observed_mbps": nearest[field],
                "download_mbps": nearest["download_mbps"],
                "upload_mbps": nearest["upload_mbps"],
            }

    rows = connection.execute("""
        SELECT checked_at, gateway, gateway_status,
               gateway_packet_loss_percent,
               gateway_latency_ms, dns_status,
               dns_hostname
        FROM server_network_diagnostics
        WHERE server_id = ?
        ORDER BY diagnostic_id DESC
        LIMIT 100
    """, (incident["server_id"],)).fetchall()

    nearest = None
    nearest_difference = None

    for row in rows:
        sample_time = parse_time(row["checked_at"])

        if sample_time is None:
            continue

        difference = abs(
            (sample_time - incident_time).total_seconds()
        )

        if difference > NETWORK_WINDOW_MINUTES * 60:
            continue

        if nearest_difference is None or difference < nearest_difference:
            nearest = dict(row)
            nearest_difference = difference

    if nearest:
        evidence["diagnostic_sample"] = nearest

    return evidence


def correlate_network_incidents(incidents, window_minutes=15):
    """Find explainable relationships between network incidents."""

    network_incidents = [
        item for item in incidents
        if (item.get("component") or "").startswith("Network ")
        or item.get("component") == "Availability"
    ]

    enriched = []

    with get_connection() as connection:
        for incident in network_incidents:
            item = dict(incident)
            item["_network_time"] = parse_time(
                item.get("first_observed")
            )

            item["_network_evidence"] = (
                collect_network_evidence(connection, item)
                if (item.get("component") or "").startswith("Network ")
                else {}
            )

            enriched.append(item)

    enriched = [
        item for item in enriched
        if item["_network_time"] is not None
    ]

    enriched.sort(key=lambda item: item["_network_time"])

    correlations = []
    seen = set()

    def add(first, second, rule, confidence, evidence):
        first_id = first["incident_id"]
        second_id = second["incident_id"]

        pair = tuple(sorted((first_id, second_id)))
        unique_key = (pair, rule)

        if unique_key in seen:
            return

        seen.add(unique_key)

        difference = abs(
            (
                second["_network_time"]
                - first["_network_time"]
            ).total_seconds()
        )

        servers = {}

        for item in (first, second):
            servers[item["server_id"]] = {
                "server_id": item["server_id"],
                "hostname": item.get("hostname"),
            }

        correlations.append({
            "correlation_id": f"network:{first_id}:{second_id}:{rule}",
            "rule": rule,
            "category": "NETWORK",
            "confidence": confidence,
            "related_incident_ids": [first_id, second_id],
            "servers": list(servers.values()),
            "components": list(dict.fromkeys([
                first.get("component", "Unknown"),
                second.get("component", "Unknown"),
            ])),
            "time_difference_seconds": int(difference),
            "time_difference_minutes": round(difference / 60, 2),
            "evidence": evidence,
            "network_evidence": [
                {
                    "incident_id": item["incident_id"],
                    "component": item.get("component"),
                    "severity": item.get("severity"),
                    "current_value": item.get("current_value"),
                    "threshold_value": item.get("threshold_value"),
                    **item["_network_evidence"],
                }
                for item in (first, second)
            ],
            "investigation_summary": (
                f"{rule.replace('_', ' ').lower().capitalize()}: "
                f"{len(servers)} affected server(s), "
                f"{round(difference / 60, 2)} minutes apart. "
                "Investigate shared network infrastructure and "
                "compare timestamps before concluding a common cause."
            ),
            "causation_warning": (
                "This is an evidence-based correlation, not proof "
                "of a shared root cause."
            ),
        })

    for index, first in enumerate(enriched):
        for second in enriched[index + 1:]:
            difference = (
                second["_network_time"] - first["_network_time"]
            ).total_seconds()

            if difference > window_minutes * 60:
                break

            first_component = first.get("component") or ""
            second_component = second.get("component") or ""

            same_server = (
                first["server_id"] == second["server_id"]
            )

            first_traffic = traffic_component(first_component)
            second_traffic = traffic_component(second_component)

            # Same server: upload and download anomalies on one interface.
            if (
                same_server
                and first_traffic
                and second_traffic
                and first_traffic["interface"] == second_traffic["interface"]
                and first_traffic["direction"] != second_traffic["direction"]
            ):
                add(
                    first,
                    second,
                    "NETWORK_BIDIRECTIONAL_SAME_INTERFACE",
                    "HIGH",
                    (
                        "Upload and download anomalies were detected "
                        "on the same server interface within the "
                        "correlation window."
                    ),
                )

            # Different servers: matching traffic direction.
            if (
                not same_server
                and first_traffic
                and second_traffic
                and first_traffic["direction"] == second_traffic["direction"]
            ):
                same_interface = (
                    first_traffic["interface"]
                    == second_traffic["interface"]
                )

                add(
                    first,
                    second,
                    "CROSS_SERVER_NETWORK_TRAFFIC",
                    "MEDIUM",
                    (
                        f"Both servers reported "
                        f"{first_traffic['direction'].lower()} anomalies "
                        f"within {window_minutes} minutes. "
                        f"Interface names match: {same_interface}."
                    ),
                )

            # Different servers with matching failed infrastructure evidence.
            if (
                not same_server
                and first_component in NETWORK_HEALTH_COMPONENTS
                and second_component in NETWORK_HEALTH_COMPONENTS
            ):
                shared_failures = find_shared_infrastructure_failures(
                    first, second
                )

                if shared_failures:
                    descriptions = []

                    for match in shared_failures:
                        if match["type"] == "SHARED_GATEWAY":
                            descriptions.append(
                                f"Both servers reported their gateway "
                                f"{match['gateway']} as UNREACHABLE."
                            )
                        elif match["type"] == "SHARED_DNS_HOSTNAME":
                            descriptions.append(
                                f"Both servers failed DNS resolution "
                                f"for {match['hostname']}."
                            )

                    add(
                        first,
                        second,
                        "CROSS_SERVER_SHARED_NETWORK_INFRASTRUCTURE",
                        "MEDIUM",
                        " ".join(descriptions) +
                        " Matching telemetry suggests a shared "
                        "infrastructure issue, but causation is not proven.",
                    )

            # Multiple different network diagnostic failures on one server.
            if (
                same_server
                and first_component in NETWORK_HEALTH_COMPONENTS
                and second_component in NETWORK_HEALTH_COMPONENTS
                and first_component != second_component
            ):
                add(
                    first,
                    second,
                    "NETWORK_DIAGNOSTIC_COMBINATION",
                    "MEDIUM",
                    (
                        f"{first_component} and {second_component} "
                        "diagnostic incidents were recorded on the same "
                        f"server within {window_minutes} minutes. "
                        "A shared infrastructure issue is possible, "
                        "but causation is not established."
                    ),
                )

            # Traffic anomaly and network-health incident on one server.
            if same_server:
                if (
                    first_traffic
                    and second_component in NETWORK_HEALTH_COMPONENTS
                ) or (
                    second_traffic
                    and first_component in NETWORK_HEALTH_COMPONENTS
                ):
                    add(
                        first,
                        second,
                        "NETWORK_TRAFFIC_WITH_HEALTH_SYMPTOM",
                        "HIGH",
                        (
                            "A traffic anomaly and a gateway, packet-loss, "
                            "latency, or DNS incident were recorded on "
                            "the same server within the correlation window."
                        ),
                    )

                # Network incident followed by server availability incident.
                if (
                    first_component.startswith("Network ")
                    and second_component == "Availability"
                ):
                    add(
                        first,
                        second,
                        "NETWORK_THEN_AVAILABILITY",
                        "MEDIUM",
                        (
                            "A network incident was observed before "
                            "a server Availability incident on the "
                            "same server."
                        ),
                    )

            # Same network health symptom on different servers.
            if (
                not same_server
                and first_component in NETWORK_HEALTH_COMPONENTS
                and first_component == second_component
            ):
                add(
                    first,
                    second,
                    "CROSS_SERVER_SHARED_NETWORK_SYMPTOM",
                    "MEDIUM",
                    (
                        f"The same network health symptom "
                        f"({first_component}) was recorded on "
                        "different servers within the correlation window."
                    ),
                )

    correlations.sort(
        key=lambda item: (
            item["time_difference_seconds"],
            item["confidence"] != "HIGH",
        )
    )

    affected_servers = {
        server["server_id"]
        for item in correlations
        for server in item["servers"]
    }

    return {
        "total_network_correlations": len(correlations),
        "affected_server_count": len(affected_servers),
        "rules_detected": sorted({
            item["rule"] for item in correlations
        }),
        "correlations": correlations,
        "notice": (
            "Network correlations use incident timestamps and nearby "
            "stored telemetry. They suggest relationships, not causation."
        ),
    }
