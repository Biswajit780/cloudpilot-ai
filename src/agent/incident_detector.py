import re
from collections import defaultdict
from datetime import datetime


# Supported log format:
# 2026-12-05 18:02:33 ERROR Database connection failed

LOG_PATTERN = re.compile(
    r"^(\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}) "
    r"(ERROR|WARNING|INFO|DEBUG) (.+)$",
    re.IGNORECASE
)


COMPONENT_KEYWORDS = {
    "CPU": ["CPU"],
    "Memory": ["MEMORY"],
    "Disk": ["DISK", "I/O"],
    "Network": ["NETWORK", "LATENCY"],
    "Database": ["DATABASE"],
    "API": ["API", "TIMEOUT"]
}


RECOVERY_KEYWORDS = {
    "CPU": ["CPU utilization returned to normal"],
    "Memory": ["memory usage returned to normal"],
    "Disk": ["disk I/O restored", "disk recovery completed"],
    "Network": ["network connectivity restored"],
    "Database": [
        "database connection restored",
        "database connection established"
    ],
    "API": [
        "api request completed successfully",
        "api service restored"
    ]
}


def parse_logs(logs):

    events = []

    for line in logs:

        match = LOG_PATTERN.match(line.strip())

        if not match:
            continue

        timestamp, level, message = match.groups()

        events.append({
            "timestamp": timestamp,
            "level": level.upper(),
            "message": message.strip()
        })

    return events


def identify_component(message):

    message_upper = message.upper()

    for component, keywords in COMPONENT_KEYWORDS.items():

        if any(
            keyword in message_upper
            for keyword in keywords
        ):
            return component

    return "General"


def group_events(events):

    grouped = defaultdict(list)

    for event in events:

        component = identify_component(event["message"])

        grouped[component].append(event)

    return grouped


def detect_recovery(component, events):

    recovery_phrases = RECOVERY_KEYWORDS.get(component, [])

    problem_indices = [
        index
        for index, event in enumerate(events)
        if event["level"] in ("ERROR", "WARNING")
    ]

    if not problem_indices:
        return False

    # Find the most recent problem event
    latest_problem_index = max(problem_indices)

    # Check only events occurring after the latest problem
    later_events = events[latest_problem_index + 1:]

    for event in later_events:

        message = event["message"].lower()

        if event["level"] == "INFO":

            if any(
                phrase in message
                for phrase in recovery_phrases
            ):
                return True

    return False
def assess_severity(component, events):

    messages = " ".join(
        event["message"].lower()
        for event in events
    )

    levels = [
        event["level"]
        for event in events
    ]

    # Disk I/O errors need high-priority investigation.
    if component == "Disk" and "ERROR" in levels:
        return "HIGH"

    # CPU thresholds.
    if component == "CPU":

        percentages = re.findall(
            r"(\d+(?:\.\d+)?)\s*%",
            messages
        )

        if percentages:

            peak = max(float(value) for value in percentages)

            if peak >= 95:
                return "CRITICAL"

            if peak >= 80:
                return "HIGH"

        if "ERROR" in levels:
            return "HIGH"

    # Memory thresholds.
    if component == "Memory":

        percentages = re.findall(
            r"(\d+(?:\.\d+)?)\s*%",
            messages
        )

        if percentages:

            peak = max(float(value) for value in percentages)

            if peak >= 95:
                return "CRITICAL"

            if peak >= 85:
                return "HIGH"

        if "ERROR" in levels:
            return "HIGH"

    # Database failures.
    if component == "Database" and "ERROR" in levels:
        return "HIGH"

    # API failures.
    if component == "API" and "ERROR" in levels:
        return "MEDIUM"

    # Network warnings.
    if component == "Network" and (
        "ERROR" in levels or "WARNING" in levels
    ):
        return "MEDIUM"

    if "ERROR" in levels:
        return "MEDIUM"

    if "WARNING" in levels:
        return "LOW"

    return "INFORMATIONAL"


def generate_incidents(logs):

    events = parse_logs(logs)

    grouped = group_events(events)

    incidents = []

    for component, component_events in grouped.items():

        # Ignore components without errors or warnings.
        problem_events = [
            event
            for event in component_events
            if event["level"] in ("ERROR", "WARNING")
        ]

        if not problem_events:
            continue

        recovery_observed = detect_recovery(
            component,
            component_events
        )

        severity = assess_severity(
            component,
            component_events
        )

        # Group duplicate messages.
        event_counts = defaultdict(int)

        for event in problem_events:
            event_counts[
                (event["level"], event["message"])
            ] += 1

        incidents.append({

            "incident_id": f"CP-{component.upper()}",

            "component": component,

            "severity": severity,

            "status": (
                "RECOVERY OBSERVED"
                if recovery_observed
                else "INVESTIGATION REQUIRED"
            ),

            "first_observed": min(
                event["timestamp"]
                for event in problem_events
            ),

            "last_observed": max(
                event["timestamp"]
                for event in problem_events
            ),

            "event_count": len(problem_events),

            "recovery_observed": recovery_observed,

            "events": [
                {
                    "level": level,
                    "message": message,
                    "occurrences": count
                }
                for (level, message), count
                in event_counts.items()
            ]

        })

    return sorted(
        incidents,
        key=lambda incident: (
            incident["severity"] != "CRITICAL",
            incident["severity"] != "HIGH",
            incident["first_observed"]
        )
    )


if __name__ == "__main__":

    from pathlib import Path
    import json

    log_file = Path("logs/server.log")

    if not log_file.exists():
        print("Log file not found.")
        raise SystemExit(1)

    logs = log_file.read_text(
        encoding="utf-8"
    ).splitlines()

    incidents = generate_incidents(logs)

    print("\n================================")
    print(" CLOUDPILOT AI INCIDENT ENGINE")
    print("================================\n")

    print(json.dumps(
        incidents,
        indent=4
    ))

    print("\nTotal incidents detected:", len(incidents))

