import json
import os
import platform
import socket
import uuid
import time
import urllib.request
import urllib.error

from pathlib import Path
from datetime import datetime, timezone
from src.logging.config import configure_logging

import psutil

from src.agent.collector import collect_metrics
from src.agent.network_diagnostics import collect_network_diagnostics
from src.agent.infrastructure_discovery import (
    discover_infrastructure,
    discover_disk_inventory,
    discover_network_interfaces,
    discover_network_routes,
    discover_default_gateway,
    discover_dns_configuration,
)

logger = configure_logging("agent")

# Persistent identity for this monitored server
AGENT_DIR = Path.home() / ".cloudpilot-agent"
SERVER_ID_FILE = AGENT_DIR / "server_id"

# Refresh gateway and DNS diagnostics once per minute.
NETWORK_DIAGNOSTICS_INTERVAL = 60
_network_diagnostics_cache = None
_network_diagnostics_last_check = 0.0


def get_cached_network_diagnostics():
    global _network_diagnostics_cache
    global _network_diagnostics_last_check

    now = time.monotonic()

    if (
        _network_diagnostics_cache is None
        or now - _network_diagnostics_last_check >= NETWORK_DIAGNOSTICS_INTERVAL
    ):
        try:
            _network_diagnostics_cache = collect_network_diagnostics()
        except Exception as error:
            logger.exception("Network diagnostics collection failed; using UNKNOWN fallback")
            _network_diagnostics_cache = {
                "checked_at": datetime.now(timezone.utc).isoformat(),
                "gateway": None,
                "gateway_check": {
                    "status": "UNKNOWN",
                    "latency_ms": None,
                    "packet_loss_percent": None,
                },
                "dns_check": {
                    "status": "UNKNOWN",
                    "hostname": "example.com",
                    "resolution_time_ms": None,
                    "resolved_addresses": [],
                },
            }

        _network_diagnostics_last_check = now

    return _network_diagnostics_cache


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

def send_heartbeat(data, max_attempts=3):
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

    for attempt in range(1, max_attempts + 1):
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                result = json.loads(response.read().decode("utf-8"))

                logger.info(
                    "Heartbeat sent successfully: %s | Status: %s | Time: %s",
                    result["hostname"],
                    result["status"],
                    result["timestamp"],
                )
                return True

        except urllib.error.HTTPError as error:
            if error.code < 500 or attempt == max_attempts:
                logger.error("Heartbeat rejected with HTTP status %s", error.code)
                return False

            logger.warning(
                "Heartbeat connection failed; attempt %s/%s",
                attempt,
                max_attempts,
            )

        except (urllib.error.URLError, TimeoutError, OSError) as error:
            if attempt == max_attempts:
                logger.error(
                    "Heartbeat failed after %s attempts: %s",
                    max_attempts,
                    type(error).__name__,
                )
                return False

            logger.warning(
                "Heartbeat connection failed; attempt %s/%s",
                attempt,
                max_attempts,
            )

        time.sleep(2 ** (attempt - 1))

    return False

def run_agent(interval=15):
    logger.info(
        "CloudPilot AI server agent starting; heartbeat_interval=%s seconds",
        interval,
    )

    while True:
        try:
            data = collect_server_data()
            send_heartbeat(data)
            time.sleep(interval)

        except KeyboardInterrupt:
            logger.info("CloudPilot AI server agent stopped")
            break

        except Exception as error:
            logger.exception("Agent loop failed")
            time.sleep(interval)

def get_container_metrics_snapshot():
    """Read the root collector's restricted Docker metrics snapshot."""
    snapshot_path = Path("/run/cloudpilot/containers.json")

    try:
        with snapshot_path.open("r", encoding="utf-8") as handle:
            snapshot = json.load(handle)

        collected_at = snapshot.get("collected_at")
        timestamp = datetime.fromisoformat(
            collected_at.replace("Z", "+00:00")
        )
        age = (datetime.now(timezone.utc) - timestamp).total_seconds()

        if age < 0 or age > 90:
            return {
                "available": False,
                "collected_at": collected_at,
                "containers": [],
                "container_count": 0,
                "error": "stale_snapshot",
            }

        return snapshot

    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        return {
            "available": False,
            "collected_at": datetime.now(timezone.utc).isoformat(),
            "containers": [],
            "container_count": 0,
            "error": "snapshot_unavailable",
        }


def collect_server_data():

    # Reuse existing CPU, memory and disk collector
    metrics = collect_metrics()

    # Collect network traffic counters
    network = psutil.net_io_counters()

    # Discover routes once and reuse them for gateway detection.
    network_routes = discover_network_routes()

    infrastructure = {
        **discover_infrastructure(),
        "disks": discover_disk_inventory(),
        "network_interfaces": discover_network_interfaces(),
        "network_routes": network_routes,
        "default_gateways": discover_default_gateway(network_routes),
        "dns_configuration": discover_dns_configuration(),
    }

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
        "network_diagnostics": get_cached_network_diagnostics(),
        "container_metrics": get_container_metrics_snapshot(),
        "infrastructure": infrastructure,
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

