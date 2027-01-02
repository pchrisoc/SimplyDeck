"""Versioned capability interface shared by providers and consumers."""
from dataclasses import dataclass
import math
import time
import re

API_VERSION = 1
# Canonical quantity units; degrees and percentages are conventional display units.
UNITS = {
    "system.temperature": "K", "system.memory": "%", "system.uptime": "s",
    "system.disk_used": "%", "system.load_1m": "1",
    "navigation.latitude": "deg", "navigation.longitude": "deg",
    "navigation.altitude": "m", "navigation.speed": "m/s",
    "mesh.nodes": "1", "environment.temperature": "K",
    "environment.humidity": "%", "environment.pressure": "Pa",
    "environment.uv_index": "1", "environment.air_quality": "1",
    "motion.heading": "deg", "motion.acceleration": "m/s²",
    "motion.angular_velocity": "rad/s", "power.charge": "%",
    "power.voltage": "V", "authentication.present": "1",
}

def unit_registry(data):
    """Custom metrics are namespaced and may not override standard units."""
    custom = data.get("metrics", {})
    if not isinstance(custom, dict) or len(custom) > 128:
        raise ValueError("metrics must be a table of at most 128 custom units")
    for cap, unit in custom.items():
        if not re.fullmatch(r"custom\.[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*){0,5}", cap) or len(cap) > 100:
            raise ValueError("custom metric IDs must use custom.* lowercase names")
        if not isinstance(unit, str) or not 1 <= len(unit) <= 24 or not unit.isprintable():
            raise ValueError("invalid custom unit")
    return dict(UNITS, **custom)

@dataclass(frozen=True)
class Reading:
    capability: str
    value: float
    unit: str
    timestamp: float
    source: str
    quality: str = "healthy"

def validate_readings(payload, provider, capabilities, now=None, *, units=None):
    units = UNITS if units is None else units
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
        if cap not in capabilities or cap in seen or item.get("unit") != units.get(cap):
            raise ValueError("undeclared, duplicate or incompatible capability")
        if type(value) not in (int, float) or not math.isfinite(value):
            raise ValueError("invalid numeric value")
        if type(stamp) not in (int, float) or not math.isfinite(stamp) or not 0 < stamp <= now + 5:
            raise ValueError("invalid timestamp")
        if quality not in ("healthy", "degraded"):
            raise ValueError("invalid quality")
        if (units[cap] == "%" and not 0 <= value <= 100 or
                cap == "navigation.latitude" and not -90 <= value <= 90 or
                cap == "navigation.longitude" and not -180 <= value <= 180):
            raise ValueError("out-of-range value")
        seen.add(cap)
        result.append(Reading(cap, value, units[cap], stamp, provider, quality))
    return result
