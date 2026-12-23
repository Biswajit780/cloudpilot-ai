import psutil
import json
from datetime import datetime, timezone

def collect_metrics():

	cpu = psutil.cpu_percent(interval=1)

	memory = psutil.virtual_memory()

	disk = psutil.disk_usage("/")

	metrics = {
	
	"timestamp": datetime.now(timezone.utc).isoformat(),
	"cpu_usage":cpu,
	"memory_usage": memory.percent,
	"available_memory_mb": round(memory.available / (1024 * 1024), 2),
	"disk_usage": disk.percent
	
	}
	
	return metrics

def check_alerts(metrics):

	alerts = []

	if metrics["cpu_usage"] > 80:
		alerts.append("HIGH CPU UTILIZATION")

	if metrics["memory_usage"] > 85:
                alerts.append("HIGH MEMORY UTILIZATION")
	
	if metrics["disk_usage"] > 90:
                alerts.append("LOW DISK CAPACITY")

	return alerts


if __name__ == "__main__":

	system_metrics = collect_metrics()
	
	alerts = check_alerts(system_metrics)
	
	print("\n===== CLOUDPILOT AI MONITOR =====")

	print(json.dumps(system_metrics, indent=4))

	if alerts:
		print("\nWARNING ALERTS:")

		for alert in alerts:
			print("ALERT:", alert)

	else:
		print("\nSystem status: HEALTHY")





