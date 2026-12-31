"""Read-only udev stable serial endpoints. Never opens a port or scans a bus."""
import json
from pathlib import Path
import stat

def serial_devices(root=Path("/dev/serial")):
    result=[]
    for category in ("by-id","by-path"):
        for path in sorted((root/category).glob("*")):
            try:
                if path.is_symlink() and stat.S_ISCHR(path.stat().st_mode):
                    result.append({"stable_path":str(path),"target":str(path.resolve())})
            except OSError:
                continue
    return result

if __name__=="__main__":
    print(json.dumps(serial_devices(),indent=2))
