from src.api.network_incident_correlation import correlate_network_incidents
from datetime import datetime, timezone


CORRELATION_WINDOW_MINUTES = 15

RESOURCE_COMPONENTS = {"CPU", "Memory", "Disk"}


def parse_timestamp(value):
    """Parse an ISO timestamp and normalize it to UTC."""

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


def get_incident_time(incident):
    """Use the first observed time for correlation."""

    return parse_timestamp(incident.get("first_observed"))


def correlate_incidents(incidents):
    """
    Find explainable relationships between server incidents.

    Correlation rules:
    1. Different components on the same server within 15 minutes.
    2. Resource incident followed by Availability incident.
    3. Same component across different servers within 15 minutes.
    4. Repeated incidents for the same server and component.

    Correlation does not prove causation.
    """

    valid_incidents = []

    for incident in incidents:
        timestamp = get_incident_time(incident)

        if timestamp is None:
            continue

        item = dict(incident)
        item["_correlation_time"] = timestamp
        valid_incidents.append(item)

    valid_incidents.sort(
        key=lambda item: item["_correlation_time"]
    )

    correlations = []
    seen_pairs = set()

    def add_correlation(first, second, rule, evidence, confidence):
        first_id = first["incident_id"]
        second_id = second["incident_id"]

        pair = tuple(sorted((first_id, second_id)))
        pair_rule = (pair, rule)

        if pair_rule in seen_pairs:
            return

        seen_pairs.add(pair_rule)

        difference = abs(
            (
                second["_correlation_time"]
                - first["_correlation_time"]
            ).total_seconds()
        )

        correlations.append({
            "correlation_id": f"{first_id}:{second_id}",
            "rule": rule,
            "confidence": confidence,
            "related_incident_ids": [first_id, second_id],
            "servers": [
                {
                    "server_id": first["server_id"],
                    "hostname": first.get("hostname"),
                },
                {
                    "server_id": second["server_id"],
                    "hostname": second.get("hostname"),
                },
            ] if first["server_id"] != second["server_id"] else [
                {
                    "server_id": first["server_id"],
                    "hostname": first.get("hostname"),
                }
            ],
            "components": list(dict.fromkeys([
                first.get("component", "Unknown"),
                second.get("component", "Unknown"),
            ])),
            "time_difference_seconds": int(difference),
            "time_difference_minutes": round(
                difference / 60, 2
            ),
            "evidence": evidence,
            "causation_warning": (
                "Correlation indicates a possible relationship; "
                "it does not prove causation."
            ),
        })

    for index, first in enumerate(valid_incidents):
        for second in valid_incidents[index + 1:]:
            difference = (
                second["_correlation_time"]
                - first["_correlation_time"]
            ).total_seconds()

            if difference > CORRELATION_WINDOW_MINUTES * 60:
                break

            same_server = (
                first["server_id"] == second["server_id"]
            )

            same_component = (
                first.get("component") == second.get("component")
            )

            first_component = first.get("component")
            second_component = second.get("component")

            # Rule 1: Different components on the same server.
            if same_server and not same_component:
                add_correlation(
                    first,
                    second,
                    "SAME_SERVER_DIFFERENT_COMPONENTS",
                    (
                        f"{first_component} and {second_component} "
                        f"incidents occurred on the same server "
                        f"within {CORRELATION_WINDOW_MINUTES} minutes."
                    ),
                    "HIGH",
                )

            # Rule 2: Resource incident followed by Availability.
            if (
                same_server
                and first_component in RESOURCE_COMPONENTS
                and second_component == "Availability"
            ):
                add_correlation(
                    first,
                    second,
                    "RESOURCE_THEN_AVAILABILITY",
                    (
                        f"{first_component} incident was observed "
                        f"before an Availability incident on the "
                        f"same server, within "
                        f"{CORRELATION_WINDOW_MINUTES} minutes."
                    ),
                    "HIGH",
                )

            # Rule 3: Same component on different servers.
            if not same_server and same_component:
                add_correlation(
                    first,
                    second,
                    "CROSS_SERVER_SAME_COMPONENT",
                    (
                        f"{first_component} incidents occurred on "
                        f"different servers within "
                        f"{CORRELATION_WINDOW_MINUTES} minutes."
                    ),
                    "MEDIUM",
                )

            # Rule 4: Repeated incidents on the same server/component.
            if same_server and same_component:
                add_correlation(
                    first,
                    second,
                    "REPEATED_SERVER_COMPONENT",
                    (
                        f"Multiple {first_component} incidents "
                        f"were recorded for the same server within "
                        f"{CORRELATION_WINDOW_MINUTES} minutes."
                    ),
                    "MEDIUM",
                )

    network_result = correlate_network_incidents(
        valid_incidents,
        window_minutes=CORRELATION_WINDOW_MINUTES,
    )

    correlations.extend(network_result["correlations"])

    correlations.sort(
        key=lambda item: (
            item["time_difference_seconds"],
            item["confidence"] != "HIGH",
        )
    )

    return {
        "total_correlations": len(correlations),
        "window_minutes": CORRELATION_WINDOW_MINUTES,
        "correlations": correlations,
        "network_summary": {
            key: value
            for key, value in network_result.items()
            if key != "correlations"
        },
        "notice": (
            "Correlations are rule-based observations. "
            "They do not establish root cause or prove causation."
        ),
    }
