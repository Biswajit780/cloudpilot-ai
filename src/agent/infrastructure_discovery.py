import platform
import psutil
import socket
from datetime import datetime, timezone


def get_os_information():
    try:
        os_info = platform.freedesktop_os_release()
        return {
            "os_name": os_info.get("NAME", platform.system()),
            "os_version": os_info.get("VERSION_ID", ""),
            "os_id": os_info.get("ID", ""),
        }
    except (AttributeError, OSError):
        return {
            "os_name": platform.system(),
            "os_version": platform.release(),
            "os_id": "",
        }


def get_cpu_model():
    model = platform.processor()

    try:
        with open("/proc/cpuinfo", encoding="utf-8") as cpu_info:
            for line in cpu_info:
                if line.lower().startswith(("model name", "hardware")):
                    model = line.split(":", 1)[1].strip()
                    break
    except OSError:
        pass

    return model or "Unknown"



def discover_disk_inventory():
    """Discover mounted disk partitions and their storage utilization."""

    disks = []

    try:
        partitions = psutil.disk_partitions(all=False)

        for partition in partitions:
            # Skip pseudo filesystems and inaccessible mount points.
            if partition.fstype in ("", "squashfs", "tmpfs", "devtmpfs", "iso9660", "udf"):
                continue

            try:
                usage = psutil.disk_usage(partition.mountpoint)
            except (PermissionError, OSError):
                continue

            disks.append({
                "device": partition.device,
                "mountpoint": partition.mountpoint,
                "filesystem": partition.fstype,
                "total_bytes": usage.total,
                "used_bytes": usage.used,
                "free_bytes": usage.free,
                "total_gb": round(usage.total / (1024 ** 3), 2),
                "used_gb": round(usage.used / (1024 ** 3), 2),
                "free_gb": round(usage.free / (1024 ** 3), 2),
                "usage_percent": usage.percent,
            })

    except (PermissionError, OSError):
        pass

    return disks




def discover_network_interfaces():
    """Discover network interfaces, addresses, status and traffic counters."""

    interfaces = []

    try:
        addresses = psutil.net_if_addrs()
        statistics = psutil.net_if_stats()
        counters = psutil.net_io_counters(pernic=True) or {}

        for interface_name, interface_addresses in addresses.items():
            stats = statistics.get(interface_name)
            traffic = counters.get(interface_name)

            ipv4_addresses = []
            ipv6_addresses = []
            mac_address = None

            for address in interface_addresses:
                if address.family == socket.AF_INET:
                    ipv4_addresses.append({
                        "address": address.address,
                        "netmask": address.netmask,
                        "broadcast": address.broadcast,
                    })
                elif address.family == socket.AF_INET6:
                    ipv6_addresses.append({
                        "address": address.address,
                        "netmask": address.netmask,
                    })
                elif getattr(psutil, "AF_LINK", None) == address.family:
                    mac_address = address.address

            interfaces.append({
                "name": interface_name,
                "mac_address": mac_address,
                "ipv4_addresses": ipv4_addresses,
                "ipv6_addresses": ipv6_addresses,
                "is_up": bool(stats.isup) if stats else False,
                "duplex": str(stats.duplex) if stats else "UNKNOWN",
                "speed_mbps": stats.speed if stats else 0,
                "mtu": stats.mtu if stats else 0,
                "bytes_sent": traffic.bytes_sent if traffic else 0,
                "bytes_received": traffic.bytes_recv if traffic else 0,
                "packets_sent": traffic.packets_sent if traffic else 0,
                "packets_received": traffic.packets_recv if traffic else 0,
                "errors_in": traffic.errin if traffic else 0,
                "errors_out": traffic.errout if traffic else 0,
                "drops_in": traffic.dropin if traffic else 0,
                "drops_out": traffic.dropout if traffic else 0,
            })

    except (PermissionError, OSError):
        pass

    return interfaces

def discover_infrastructure():
    os_info = get_os_information()

    total_memory_bytes = psutil.virtual_memory().total
    total_memory_mb = round(total_memory_bytes / (1024 ** 2), 2)

    boot_time = psutil.boot_time()
    uptime_seconds = max(0, int(datetime.now().timestamp() - boot_time))

    return {
        "hostname": socket.gethostname(),
        "os_name": os_info["os_name"],
        "os_version": os_info["os_version"],
        "os_id": os_info["os_id"],
        "kernel_version": platform.release(),
        "architecture": platform.machine(),
        "cpu_model": get_cpu_model(),
        "cpu_physical_cores": psutil.cpu_count(logical=False) or 0,
        "cpu_logical_cores": psutil.cpu_count(logical=True) or 0,
        "total_memory_mb": total_memory_mb,
        "total_memory_gb": round(total_memory_mb / 1024, 2),
        "uptime_seconds": uptime_seconds,
        "discovered_at": datetime.now(timezone.utc).isoformat(),
    }
