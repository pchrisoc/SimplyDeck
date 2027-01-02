"""One bounded sampling invocation; every provider runs outside the dashboard."""
import json
import socket
import shutil
import os
import stat
import math
import urllib.request
import sys
import time
from pathlib import Path
from .contracts import UNITS
from .telemetry import snapshot

MAX_BYTES = 65536

def record(cap,value,stamp=None,quality="healthy", units=None):
    return dict(capability=cap,value=value,unit=(units or UNITS)[cap],timestamp=time.time() if stamp is None else stamp,quality=quality)

def sample(p):
    kind, settings, caps = p["kind"],p["settings"],p["capabilities"]
    units = p.get("units") or UNITS
    if kind=="system":
        s=snapshot()
        disk = shutil.disk_usage("/")
        values={"system.disk_used": disk.used*100/max(1,disk.total),
                "system.load_1m": s["load_average"][0] if s["load_average"] else None,
                "system.temperature": None if s["temperature_c"] is None else s["temperature_c"]+273.15,
                "system.memory":s["memory"]["percent"],"system.uptime":s["uptime_seconds"]}
        return [record(c,v) for c,v in values.items() if v is not None]
    if kind=="simulation":
        return [record(c,v,quality="degraded",units=units) for c,v in settings["values"].items()]
    if kind=="sysfs":
        results=[]
        for cap,channel in settings["channels"].items():
            try:
                # Resolve symlinks within sysfs; never write or probe a bus.
                path=Path(channel["path"]).resolve(strict=True)
                if not path.is_relative_to("/sys"): continue
                with path.open() as f:
                    raw=f.read(256)
                results.append(record(cap,float(raw)*channel["scale"]+channel["offset"],units=units))
            except (OSError,ValueError):
                continue
        return results
    if kind=="http_json":
        # No redirect or proxy inheritance: never forward a token to another host.
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*args,**kwargs): return None
        headers={"Accept":"application/json","User-Agent":"SimplyDeck/1"}
        token_path=settings["bearer_file"]
        if token_path:
            fd=os.open(token_path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
            with os.fdopen(fd,"rb") as f:
                st=os.fstat(f.fileno())
                if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077:
                    raise ValueError("bearer token must be in a private user-owned regular file")
                token=f.read(4097).decode().strip()
            if not token or len(token)>4096 or any(not 33<=ord(c)<=126 for c in token):
                raise ValueError("invalid bearer token")
            headers["Authorization"]="Bearer "+token
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
        req=urllib.request.Request(settings["url"],headers=headers,method="GET")
        with opener.open(req,timeout=p["timeout"]) as response:
            data=response.read(MAX_BYTES+1)
        if len(data)>MAX_BYTES: raise ValueError("oversize input")
        obj=json.loads(data)
        def lookup(path):
            value=obj
            for key in path:
                if type(key) is int and not isinstance(value,list): raise ValueError("expected array")
                if isinstance(key,str) and not isinstance(value,dict): raise ValueError("expected object")
                value=value[key]
            return value
        result=[]
        for cap,channel in settings["channels"].items():
            try:
                raw=lookup(channel["path"])
                if type(raw) not in (int,float,str): continue
                value=float(raw)*channel.get("scale",1)+channel.get("offset",0)
                stamp=float(lookup(channel["timestamp_path"])) if "timestamp_path" in channel else time.time()
                if math.isfinite(value) and math.isfinite(stamp):
                    result.append(record(cap,value,stamp,units=units))
            except (ValueError,TypeError,KeyError,IndexError,OverflowError):
                continue
        return result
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
