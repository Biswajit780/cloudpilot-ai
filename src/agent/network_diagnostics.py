import re
import socket
import subprocess
import time
from datetime import datetime, timezone


def discover_default_gateway():
    """Discover the default IPv4 gateway."""

    try:
        result = subprocess.run(
            ["ip", "-4", "route", "show", "default"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )

        match = re.search(r"\bdefault via (\S+)", result.stdout)

        return match.group(1) if match else None

    except (OSError, subprocess.TimeoutExpired):
        return None


def check_gateway(gateway):
    """Measure gateway reachability, latency and packet loss."""

    if not gateway:
        return {
            "status": "UNKNOWN",
            "latency_ms": None,
            "packet_loss_percent": None,
        }

    try:
        result = subprocess.run(
            ["ping", "-n", "-c", "3", "-W", "1", gateway],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
            env={"LC_ALL": "C"},
        )

        output = result.stdout

        loss_match = re.search(r"([\d.]+)% packet loss", output)
        latency_match = re.search(
            r"=\s*[\d.]+/([\d.]+)/",
            output,
        )

        packet_loss = (
            float(loss_match.group(1)) if loss_match else None
        )

        latency = (
            float(latency_match.group(1)) if latency_match else None
        )

        status = (
            "HEALTHY"
            if packet_loss == 0
            else "DEGRADED"
            if packet_loss is not None
            else "UNREACHABLE"
        )

        return {
            "status": status,
            "latency_ms": latency,
            "packet_loss_percent": packet_loss,
        }

    except (OSError, subprocess.TimeoutExpired):
        return {
            "status": "UNKNOWN",
            "latency_ms": None,
            "packet_loss_percent": None,
        }


def check_dns():
    """Check DNS resolution and measure lookup duration."""

    hostname = "example.com"
    started = time.perf_counter()

    try:
        result = subprocess.run(
            ["getent", "ahostsv4", hostname],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
            env={"LC_ALL": "C"},
        )

        addresses = sorted({
            line.split()[0]
            for line in result.stdout.splitlines()
            if line.strip()
        })

        duration = round(
            (time.perf_counter() - started) * 1000,
            2,
        )

        return {
            "status": "HEALTHY" if addresses else "FAILED",
            "hostname": hostname,
            "resolution_time_ms": duration,
            "resolved_addresses": addresses,
        }

    except (OSError, subprocess.TimeoutExpired):
        return {
            "status": "FAILED",
            "hostname": hostname,
            "resolution_time_ms": None,
            "resolved_addresses": [],
        }


def collect_network_diagnostics():
    """Collect gateway and DNS health diagnostics."""

    gateway = discover_default_gateway()

    return {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "gateway": gateway,
        "gateway_check": check_gateway(gateway),
        "dns_check": check_dns(),
    }
