#!/usr/bin/env python3
"""Collect Docker container telemetry for the CloudPilot agent."""
import json
import math
import os
import re
import subprocess
import tempfile
from datetime import datetime, timezone
from pathlib import Path

OUTPUT = Path("/run/cloudpilot/containers.json")
DOCKER = "/usr/bin/docker"

_UNIT_FACTORS = {
    "b": 1,
    "kb": 1000,
    "mb": 1000**2,
    "gb": 1000**3,
    "tb": 1000**4,
    "kib": 1024,
    "mib": 1024**2,
    "gib": 1024**3,
    "tib": 1024**4,
}


def docker_json(command):
    result = subprocess.run(
        command, capture_output=True, text=True, timeout=20, check=True
    )
    return [
        json.loads(line)
        for line in result.stdout.splitlines()
        if line.strip()
    ]


def parse_bytes(value):
    """Convert Docker's human-readable byte value into an integer."""
    if value is None:
        return None
    match = re.fullmatch(
        r"\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]+)?\s*", str(value)
    )
    if not match:
        return None
    amount = float(match.group(1))
    unit = (match.group(2) or "B").lower()
    factor = _UNIT_FACTORS.get(unit)
    if factor is None or not math.isfinite(amount):
        return None
    return int(amount * factor)


def parse_network_io(value):
    """Docker NetIO is formatted as RX / TX."""
    if not value or "/" not in str(value):
        return None, None
    rx, tx = str(value).split("/", 1)
    return parse_bytes(rx), parse_bytes(tx)


def parse_memory_usage(value):
    """Return (usage_bytes, limit_bytes) from Docker's MemUsage field."""
    if not value or "/" not in str(value):
        return None, None
    usage, limit = str(value).split("/", 1)
    return parse_bytes(usage), parse_bytes(limit)


def main():
    collected_at = datetime.now(timezone.utc).isoformat()
    try:
        containers = docker_json([
            DOCKER, "ps", "-a", "--no-trunc", "--format", "{{json .}}"
        ])
        stats = docker_json([
            DOCKER, "stats", "--no-stream", "--format", "{{json .}}"
        ])

        container_ids = [
            item["ID"] for item in containers if item.get("ID")
        ]
        restart_counts = {}
        image_ids = {}
        if container_ids:
            result = subprocess.run(
                [
                    DOCKER, "inspect", "--format",
                    "{{.Id}} {{.RestartCount}} {{.Image}}",
                    *container_ids,
                ],
                capture_output=True, text=True, timeout=20, check=True,
            )
            for line in result.stdout.splitlines():
                parts = line.split()
                if len(parts) == 3:
                    try:
                        restart_counts[parts[0]] = int(parts[1])
                        image_ids[parts[0]] = parts[2]
                    except ValueError:
                        continue

        stats_by_name = {item.get("Name"): item for item in stats}
        output = []
        for item in containers:
            name = item.get("Names", "")
            full_id = item.get("ID", "")
            stat = stats_by_name.get(name, {})
            rx_bytes, tx_bytes = parse_network_io(stat.get("NetIO"))
            memory_usage_bytes, memory_limit_bytes = parse_memory_usage(
                stat.get("MemUsage")
            )
            status = item.get("Status")
            status_lower = (status or "").lower()
            health = (
                "unhealthy" if "(unhealthy)" in status_lower
                else "healthy" if "(healthy)" in status_lower
                else None
            )

            output.append({
                "name": name,
                "id": full_id[:12],
                "full_id": full_id,
                "image": item.get("Image"),
                "image_id": image_ids.get(full_id),
                "state": item.get("State"),
                "status": status,
                "health": health,
                "cpu_percent": stat.get("CPUPerc"),
                "memory_usage": stat.get("MemUsage"),
                "memory_percent": stat.get("MemPerc"),
                "memory_usage_bytes": memory_usage_bytes,
                "memory_limit_bytes": memory_limit_bytes,
                "network_io": stat.get("NetIO"),
                "network_rx_bytes": rx_bytes,
                "network_tx_bytes": tx_bytes,
                "block_io": stat.get("BlockIO"),
                "pids": stat.get("PIDs"),
                "restart_count": restart_counts.get(full_id),
            })

        payload = {
            "available": True,
            "collected_at": collected_at,
            "container_count": len(output),
            "containers": output,
            "error": None,
        }
    except Exception as error:
        payload = {
            "available": False,
            "collected_at": collected_at,
            "container_count": 0,
            "containers": [],
            "error": type(error).__name__,
        }

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(dir=str(OUTPUT.parent))
    try:
        with os.fdopen(fd, "w") as handle:
            json.dump(payload, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.chown(temporary, 0, 1000)
        os.chmod(temporary, 0o640)
        os.replace(temporary, OUTPUT)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


if __name__ == "__main__":
    main()
