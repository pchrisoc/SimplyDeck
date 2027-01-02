"""Strict configuration, atomic activation and one-generation rollback."""
import argparse
import math
import os
from pathlib import Path
import re
import tempfile
import tomllib
from urllib.parse import urlsplit
from dataclasses import dataclass, field
from .contracts import API_VERSION, UNITS, unit_registry
from .dashboard_model import parse_preferences

DEFAULT = 'version = 1\n'
KINDS = {
    "system": ("local", {}, (), ("system.temperature","system.memory","system.uptime","system.disk_used","system.load_1m")),
    "gpsd": ("tcp", {"host": str, "port": int}, (), ("navigation.latitude","navigation.longitude","navigation.altitude","navigation.speed")),
    "serial_json": ("usb/uart", {"device": str, "baud": int}, ("pyserial",), ()),
    "sysfs": ("sysfs", {"channels": dict}, (), ()),
    "json_file": ("file", {"path": str}, (), ()),
    "http_json": ("https", {"url": str, "channels": dict, "bearer_file": str}, (), ()),
    "command": ("process", {"argv": list}, (), ()),
    "simulation": ("virtual", {"values": dict}, (), ()),
}
@dataclass(frozen=True)
class Provider:
    id: str
    kind: str
    capabilities: tuple
    priority: int
    interval: float
    timeout: float
    stale_after: float
    settings: dict
    api_version: int = API_VERSION
    units: dict = field(default_factory=dict)

def _absolute(value):
    return isinstance(value, str) and value.startswith("/") and "\x00" not in value

def parse(text):
    data = tomllib.loads(text)
    if set(data) - {"version", "providers", "retention_days", "metrics", "dashboard", "login"} or type(data.get("version")) is not int or data["version"] != 1:
        raise ValueError("unsupported configuration version or keys")
    units = unit_registry(data)
    parse_preferences(data, units)
    retention = data.get("retention_days", 30)
    if type(retention) != int or not 1 <= retention <= 3650:
        raise ValueError("retention_days must be 1..3650")
    providers = [Provider("system", "system", KINDS["system"][3], 100, 2, 2, 10, {})]
    ids = {"system"}
    entries = data.get("providers", [])
    if not isinstance(entries, list):
        raise ValueError("providers must be an array of tables")
    if len(entries) > 32:
        raise ValueError("at most 32 providers supported")
    for item in entries:
        if not isinstance(item, dict) or set(item) - {"id","kind","api_version","capabilities","priority","interval","timeout","stale_after","settings","enabled"}:
            raise ValueError("invalid provider keys")
        pid, kind = item.get("id"), item.get("kind")
        if not isinstance(pid, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", pid) or pid in ids:
            raise ValueError("invalid or duplicate provider id")
        ids.add(pid)
        if not isinstance(kind,str) or kind not in KINDS or kind == "system" or type(item.get("api_version")) is not int or item["api_version"] != API_VERSION:
            raise ValueError("unknown provider or incompatible API")
        caps = item.get("capabilities", list(KINDS[kind][3]))
        if not isinstance(caps, list) or not caps or any(not isinstance(c,str) or c not in units for c in caps) or len(set(caps)) != len(caps):
            raise ValueError("invalid capabilities")
        if KINDS[kind][3] and not set(caps) <= set(KINDS[kind][3]):
            raise ValueError("provider cannot supply requested capability")
        if any(c.startswith("system.") for c in caps):
            raise ValueError("system capabilities reserved")
        settings = item.get("settings", {})
        schema = KINDS[kind][1]
        if kind == "http_json" and isinstance(settings, dict):
            settings = dict(settings, bearer_file=settings.get("bearer_file", ""))
        if not isinstance(settings, dict) or set(settings) != set(schema) or any(type(settings[k]) != t for k,t in schema.items()):
            raise ValueError("invalid provider settings")
        if kind == "serial_json" and (not settings["device"].startswith(("/dev/serial/by-id/", "/dev/serial/by-path/")) or ".." in settings["device"].split("/") or not 1200 <= settings["baud"] <= 4000000):
            raise ValueError("serial requires stable udev path and valid baud")
        if kind == "gpsd" and (not settings["host"] or not 1 <= settings["port"] <= 65535):
            raise ValueError("invalid GPSD endpoint")
        if kind == "sysfs":
            channels=settings["channels"]
            if set(channels)!=set(caps):
                raise ValueError("sysfs channels must match capabilities")
            for channel in channels.values():
                if not isinstance(channel,dict) or set(channel)!={"path","scale","offset"}:
                    raise ValueError("sysfs channel needs path, scale and offset")
                path=channel["path"]
                if not isinstance(path,str) or not path.startswith("/sys/") or ".." in path.split("/") or "\x00" in path:
                    raise ValueError("sysfs path must be within /sys")
                if any(type(channel[k]) not in (float,int) or not math.isfinite(channel[k]) for k in ("scale","offset")):
                    raise ValueError("invalid sysfs conversion")
        if kind == "http_json":
            url = settings["url"]
            try:
                endpoint = urlsplit(url)
                port = endpoint.port
            except ValueError:
                raise ValueError("invalid monitoring endpoint") from None
            if (len(url)>2048 or not url.isprintable() or any(c.isspace() for c in url) or
                not endpoint.hostname or endpoint.username is not None or endpoint.password is not None or
                endpoint.fragment or (endpoint.scheme != "https" and not
                (endpoint.scheme == "http" and endpoint.hostname in ("localhost","127.0.0.1","::1")))):
                raise ValueError("monitoring endpoint must use HTTPS (HTTP only for localhost), without URL credentials")
            if settings["bearer_file"] and (not _absolute(settings["bearer_file"]) or endpoint.scheme != "https"):
                raise ValueError("bearer token requires an absolute private file and HTTPS")
            channels = settings["channels"]
            if set(channels) != set(caps):
                raise ValueError("HTTP channels must match capabilities")
            def valid_path(path):
                return isinstance(path,list) and len(path)<=32 and all(
                    (type(k) is int and 0<=k<=100000) or (isinstance(k,str) and len(k)<=256 and k.isprintable()) for k in path)
            for channel in channels.values():
                if (not isinstance(channel,dict) or set(channel)-{"path","scale","offset","timestamp_path"} or
                    "path" not in channel or not valid_path(channel["path"]) or
                    ("timestamp_path" in channel and not valid_path(channel["timestamp_path"])) or
                    any(type(channel.get(k,d)) not in (int,float) or not math.isfinite(channel.get(k,d)) for k,d in (("scale",1),("offset",0)))):
                    raise ValueError("invalid HTTP channel path or conversion")
        if kind == "json_file" and not _absolute(settings["path"]):
            raise ValueError("absolute input path required")
        if kind == "command" and (not settings["argv"] or not _absolute(settings["argv"][0]) or any(not isinstance(a,str) or "\x00" in a for a in settings["argv"])):
            raise ValueError("command requires absolute executable and argument list")
        if kind == "simulation" and (set(settings["values"]) != set(caps) or any(type(v) not in (int,float) or not math.isfinite(v) for v in settings["values"].values())):
            raise ValueError("simulation values must match capabilities")
        interval, timeout, stale = (item.get(k,d) for k,d in (("interval",2),("timeout",3),("stale_after",15)))
        if any(type(v) not in (int,float) or not .1 <= v <= 3600 for v in (interval,timeout,stale)) or timeout > 30 or stale < interval:
            raise ValueError("invalid timing")
        priority = item.get("priority", 0)
        enabled = item.get("enabled", True)
        if type(priority) is not int or type(enabled) is not bool:
            raise ValueError("invalid priority or enabled")
        if enabled:
            providers.append(Provider(pid,kind,tuple(caps),priority,interval,timeout,stale,settings,units={c:units[c] for c in caps}))
    return providers, retention

def preferences(text):
    data = tomllib.loads(text)
    return parse_preferences(data, unit_registry(data))

def load_preferences(path=None):
    path = path or config_path()
    for candidate in (path, path.with_suffix(".previous.toml")):
        try:
            text = candidate.read_text()
            parse(text)
            return preferences(text)
        except (OSError, ValueError, TypeError):
            pass
    return preferences(DEFAULT)

def config_path():
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home()/".config"))/"simplydeck"/"config.toml"

def atomic_write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,"w") as f:
            f.write(text); f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def activate(path, text):
    parse(text)
    old = path.read_text() if path.exists() else DEFAULT
    try:
        parse(old)
    except ValueError:
        old = None
    if old is not None:
        atomic_write(path.with_suffix(".previous.toml"), old)
    atomic_write(path,text)

def rollback(path):
    activate(path,path.with_suffix(".previous.toml").read_text())

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("action",choices=["validate","apply","rollback"])
    ap.add_argument("file",nargs="?",type=Path)
    ap.add_argument("--target",type=Path,default=config_path())
    a=ap.parse_args()
    if a.action=="rollback":
        rollback(a.target)
    else:
        if a.file is None: ap.error("file required")
        text=a.file.read_text(); parse(text)
        if a.action=="apply": activate(a.target,text)
    print("Configuration OK")

if __name__=="__main__":
    main()
