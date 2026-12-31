"""One bounded sampling invocation; every provider runs outside the dashboard."""
import json
import socket
import sys
import time
from pathlib import Path
from .contracts import UNITS
from .telemetry import snapshot

MAX_BYTES = 65536

def record(cap,value,stamp=None,quality="healthy"):
    return dict(capability=cap,value=value,unit=UNITS[cap],timestamp=time.time() if stamp is None else stamp,quality=quality)

def sample(p):
    kind, settings, caps = p["kind"],p["settings"],p["capabilities"]
    if kind=="system":
        s=snapshot()
        values={"system.temperature": None if s["temperature_c"] is None else s["temperature_c"]+273.15,
                "system.memory":s["memory"]["percent"],"system.uptime":s["uptime_seconds"]}
        return [record(c,v) for c,v in values.items() if v is not None]
    if kind=="simulation":
        return [record(c,v,quality="degraded") for c,v in settings["values"].items()]
    if kind=="sysfs":
        results=[]
        for cap,channel in settings["channels"].items():
            try:
                # Resolve symlinks within sysfs; never write or probe a bus.
                path=Path(channel["path"]).resolve(strict=True)
                if not path.is_relative_to("/sys"): continue
                with path.open() as f:
                    raw=f.read(256)
                results.append(record(cap,float(raw)*channel["scale"]+channel["offset"]))
            except (OSError,ValueError):
                continue
        return results
    if kind=="json_file":
        with open(settings["path"],"rb") as f:
            data=f.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES: raise ValueError("oversize input")
        return json.loads(data)
    if kind=="serial_json":
        import serial
        with serial.Serial(settings["device"], settings["baud"], timeout=p["timeout"]) as port:
            data=port.read_until(size=MAX_BYTES+1)
        if len(data)>MAX_BYTES: raise ValueError("oversize input")
        return json.loads(data)
    if kind=="gpsd":
        with socket.create_connection((settings["host"],settings["port"]),p["timeout"]) as sock:
            sock.settimeout(p["timeout"])
            sock.sendall(b'?WATCH={"enable":true,"json":true};\n')
            with sock.makefile("rb") as stream:
                while True:
                    line=stream.readline(MAX_BYTES+1)
                    if not line or len(line)>MAX_BYTES: raise ValueError("invalid GPSD response")
                    obj=json.loads(line)
                    if obj.get("class")=="TPV":
                        if obj.get("mode",0)<2: return []
                        from datetime import datetime
                        stamp=datetime.fromisoformat(obj["time"].replace("Z","+00:00")).timestamp()
                        fields={"navigation.latitude":"lat","navigation.longitude":"lon","navigation.altitude":"altHAE","navigation.speed":"speed"}
                        return [record(c,obj[k],stamp) for c,k in fields.items() if c in caps and k in obj]
    raise ValueError("unsupported provider")

if __name__=="__main__":
    print(json.dumps(sample(json.load(sys.stdin)),allow_nan=False))
