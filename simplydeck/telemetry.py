"""Read local Linux telemetry without network or third-party libraries."""
import os
import socket
import time
from pathlib import Path

def memory(path="/proc/meminfo"):
    fields = {}
    for line in Path(path).read_text().splitlines():
        if ":" not in line:
            continue
        key, value = line.split(":", 1)
        try:
            fields[key] = int(value.strip().split()[0]) * 1024
        except (ValueError, IndexError):
            pass
    total = fields.get("MemTotal", 0)
    available = fields.get("MemAvailable", 0)
    return {"total": total, "used": max(0, total - available),
            "percent": round(100 * (total - available) / total, 1) if total else None}

def cpu_temperature(path="/sys/class/thermal/thermal_zone0/temp"):
    try:
        return round(int(Path(path).read_text().strip()) / 1000, 1)
    except (OSError, ValueError):
        return None

def uptime(path="/proc/uptime"):
    try:
        return int(float(Path(path).read_text().split()[0]))
    except (OSError, ValueError, IndexError):
        return None

def snapshot():
    try:
        load = [round(value, 2) for value in os.getloadavg()]
    except (OSError, AttributeError):
        load = None
    return {"host": socket.gethostname(), "timestamp": int(time.time()),
            "temperature_c": cpu_temperature(), "memory": memory(),
            "uptime_seconds": uptime(), "load_average": load}
