"""Versioned capability interface shared by providers and consumers."""
from dataclasses import dataclass
import math
import time

API_VERSION = 1
# Canonical quantity units; degrees and percentages are conventional display units.
UNITS = {
    "system.temperature": "K", "system.memory": "%", "system.uptime": "s",
    "navigation.latitude": "deg", "navigation.longitude": "deg",
    "navigation.altitude": "m", "navigation.speed": "m/s",
    "mesh.nodes": "1", "environment.temperature": "K",
    "environment.humidity": "%", "environment.pressure": "Pa",
    "environment.uv_index": "1", "environment.air_quality": "1",
    "motion.heading": "deg", "motion.acceleration": "m/s²",
    "motion.angular_velocity": "rad/s", "power.charge": "%",
    "power.voltage": "V", "authentication.present": "1",
}

@dataclass(frozen=True)
class Reading:
    capability: str
    value: float
    unit: str
    timestamp: float
    source: str
    quality: str = "healthy"

def validate_readings(payload, provider, capabilities, now=None):
    now = time.time() if now is None else now
    if not isinstance(payload, list):
        raise ValueError("readings must be an array")
    result = []
    seen = set()
    for item in payload:
        if not isinstance(item, dict):
            raise ValueError("reading must be an object")
        cap = item.get("capability")
        value = item.get("value")
        stamp = item.get("timestamp")
        quality = item.get("quality", "healthy")
        if cap not in capabilities or cap in seen or item.get("unit") != UNITS.get(cap):
            raise ValueError("undeclared, duplicate or incompatible capability")
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("invalid numeric value")
        if type(stamp) not in (int, float) or not math.isfinite(stamp) or not 0 < stamp <= now + 5:
            raise ValueError("invalid timestamp")
        if quality not in ("healthy", "degraded"):
            raise ValueError("invalid quality")
        if (UNITS[cap] == "%" and not 0 <= value <= 100 or
                cap == "navigation.latitude" and not -90 <= value <= 90 or
                cap == "navigation.longitude" and not -180 <= value <= 180):
            raise ValueError("out-of-range value")
        seen.add(cap)
        result.append(Reading(cap, value, UNITS[cap], stamp, provider, quality))
    return result
