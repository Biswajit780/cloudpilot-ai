import json
import os
import platform
import socket
import uuid
import os
import time
import urllib.request
import urllib.error

from pathlib import Path
from datetime import datetime, timezone

import psutil

from src.agent.collector import collect_metrics
from src.agent.infrastructure_discovery import (
    discover_infrastructure,
    discover_disk_inventory,
)


# Persistent identity for this monitored server
AGENT_DIR = Path.home() / ".cloudpilot-agent"
SERVER_ID_FILE = AGENT_DIR / "server_id"


def get_server_id():
    AGENT_DIR.mkdir(parents=True, exist_ok=True)

    # Allow an administrator to provide a server ID
    configured_id = os.getenv("CP_SERVER_ID")

    if configured_id:
        return configured_id

    # Reuse the existing ID across agent restarts
    if SERVER_ID_FILE.exists():
        return SERVER_ID_FILE.read_text().strip()

    server_id = str(uuid.uuid4())

    SERVER_ID_FILE.write_text(server_id)

    return server_id

def get_server_ip():

    for interface, addresses in psutil.net_if_addrs().items():

        for address in addresses:

            if address.family == socket.AF_INET:

                ip = address.address

                if not ip.startswith("127.") and not ip.startswith("169.254."):
                    return ip

    return "127.0.0.1"

def send_heartbeat(data):
    api_url = os.getenv(
        "CP_API_URL",
        "http://127.0.0.1:8000"
    )

    token = os.getenv("CP_AGENT_TOKEN")

    if not token:
        raise RuntimeError("CP_AGENT_TOKEN is not configured")

    url = f"{api_url.rstrip('/')}/servers/heartbeat"

    payload = json.dumps(data).encode("utf-8")

    request = urllib.request.Request(
        url,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "X-Agent-Token": token
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            result = json.loads(response.read().decode("utf-8"))
            print(
                f"[SUCCESS] {result['hostname']} | "
                f"Status: {result['status']} | "
                f"Time: {result['timestamp']}"
            )

    except urllib.error.HTTPError as error:
        print(f"[HTTP ERROR] {error.code}: {error.read().decode()}")

    except urllib.error.URLError as error:
        print(f"[CONNECTION ERROR] {error.reason}")


def run_agent(interval=15):
    print("================================")
    print(" CLOUDPILOT AI SERVER AGENT")
    print("================================")
    print(f"Heartbeat interval: {interval} seconds")
    print("Press CTRL+C to stop.\n")

    while True:
        try:
            data = collect_server_data()
            send_heartbeat(data)
            time.sleep(interval)

        except KeyboardInterrupt:
            print("\nCloudPilot AI agent stopped.")
            break

        except Exception as error:
            print(f"[AGENT ERROR] {error}")
            time.sleep(interval)

def collect_server_data():

    # Reuse existing CPU, memory and disk collector
    metrics = collect_metrics()

    # Collect network traffic counters
    network = psutil.net_io_counters()

    # Identify the current machine
    server_data = {
        "server_id": get_server_id(),
        "hostname": socket.gethostname(),
        "ip_address": get_server_ip(),
        "platform": platform.platform(),
        "agent_version": "1.0.0",
        "timestamp": datetime.now(timezone.utc).isoformat(),

        "cpu_usage": metrics["cpu_usage"],
        "memory_usage": metrics["memory_usage"],
        "available_memory_mb": metrics["available_memory_mb"],
        "disk_usage": metrics["disk_usage"],

        "network_sent_bytes": network.bytes_sent,
        "network_recv_bytes": network.bytes_recv,
        "infrastructure": {
            **discover_infrastructure(),
            "disks": discover_disk_inventory(),
        },
    }

    return server_data


if __name__ == "__main__":
    run_agent(interval=15)

    data = collect_server_data()

    print("\n================================")
    print(" CLOUDPILOT AI SERVER AGENT")
    print("================================\n")

    print(json.dumps(data, indent=4))

    print("\nAgent collection completed successfully.")

