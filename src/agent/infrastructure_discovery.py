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
