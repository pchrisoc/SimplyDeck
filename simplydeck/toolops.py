"""Bounded, user-initiated operations for SimplyDeck's CLI."""
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import shlex
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET

from .branding import print_logo
from .config import atomic_write, activate, config_path, parse, DEFAULT
from .discovery import serial_devices
from .telemetry import snapshot
from .runtime import invoke, choose

ROOT = Path(__file__).resolve().parent.parent
def state():
    return Path(os.environ.get("XDG_STATE_HOME", Path.home()/".local/state"))/"simplydeck"

def data():
    return Path(os.environ.get("XDG_DATA_HOME", Path.home()/".local/share"))/"simplydeck"

def required(value, label):
    if not value or not value.strip() or any(ord(c)<32 for c in value):
        raise ValueError(f"Provide {label} (use --value in unattended mode)")
    return value.strip()

def token(value, label):
    value = required(value, label)
    if not re.fullmatch(r"[A-Za-z0-9_.:@%+/-]+", value) or value.startswith("-"):
        raise ValueError(f"Invalid {label}")
    return value

def execute(argv, timeout=30, interactive=False):
    argv = [str(a) for a in argv]
    if not shutil.which(argv[0]):
        raise ValueError(f"{argv[0]} unavailable; install its optional module using sd apps")
    print("+", shlex.join(argv), flush=True)
    # Use explicit argv and no shell. Interactive foreground programs own the terminal.
    subprocess.run(argv, check=True, timeout=None if interactive else timeout,
                   stdin=None if interactive else subprocess.DEVNULL)

def seq(*commands):
    failures = []
    for argv in commands:
        try:
            execute(argv)
        except (OSError, ValueError, subprocess.SubprocessError) as e:
            print(e, file=sys.stderr)
            failures.append(str(e))
    if failures:
        raise ValueError(f"{len(failures)} check(s) unavailable or failed")

def setup(action, *args):
    execute([sys.executable, "-I", ROOT/"install/setup.py", "--action", action, *args],
            interactive=True)

def refresh_release():
    # Reuse the installed bootstrap outside its source directory so it downloads
    # the official repository rather than reinstalling the local copy.
    with tempfile.TemporaryDirectory() as td:
        stage=Path(td)/"simplydeck.sh"
        shutil.copyfile(ROOT/"install/simplydeck.sh",stage)
        execute(["bash",stage,"--action","update","--apply"],interactive=True)


def setup_menu():
    execute([sys.executable, "-I", ROOT/"install/setup.py"], interactive=True)

def status():
    s = snapshot()
    disk = shutil.disk_usage("/")
    s["disk"] = {"total": disk.total, "used": disk.used, "free": disk.free}
    print(json.dumps(s, indent=2))

def live():
    while True:
        status()
        time.sleep(3)

def hardware():
    print(json.dumps({"serial": serial_devices(),
        "i2c_controllers": sorted(str(p) for p in Path("/dev").glob("i2c-*")),
        "gpio_controllers": sorted(str(p) for p in Path("/dev").glob("gpiochip*")),
        "usb": sorted(p.name for p in Path("/sys/bus/usb/devices").glob("*")),
        "power": sorted(p.name for p in Path("/sys/class/power_supply").glob("*"))}, indent=2))
    print("Read-only discovery; no bus scanning or device opening.")

def restore_config(value):
    base = state()/"backups"
    name = token(value, "backup directory name")
    if "/" in name or name in (".", ".."):
        raise ValueError("Use a backup directory name, not a path")
    src = base/name/"simplydeck/config.toml"
    if not src.resolve().is_relative_to(base.resolve()) or not src.is_file():
        raise ValueError("Backup configuration not found")
    text = src.read_text()
    parse(text)
    activate(config_path(), text)
    print("Provider configuration restored; previous valid config retained.")

def backups():
    for p in sorted((state()/"backups").glob("*"), reverse=True):
        if p.is_dir() and not p.is_symlink(): print(p.name)

def apt_update():
    execute(["sudo","apt-get","update"], interactive=True)
    execute(["sudo","apt-get","--no-remove","upgrade"], interactive=True)

def power_status():
    for p in sorted(Path("/sys/class/power_supply").glob("*")):
        attrs={k:(p/k).read_text().strip() for k in ("type","status","capacity","voltage_now","current_now") if (p/k).is_file()}
        print(p.name, json.dumps(attrs))
    for p in sorted(Path("/sys/devices/system/cpu/cpufreq").glob("policy*")):
        print(p.name, (p/"scaling_governor").read_text().strip())
    status()

def power_profile(value):
    profile = required(value, "power profile: power-saver, balanced or performance")
    if profile not in ("power-saver","balanced","performance"):
        raise ValueError("Unknown power profile")
    execute(["powerprofilesctl","set",profile])

def governor(value):
    target=required(value,"CPU governor")
    if not re.fullmatch(r"[a-z0-9_]+",target): raise ValueError("Invalid governor")
    policies=sorted(Path("/sys/devices/system/cpu/cpufreq").glob("policy*"))
    if not policies: raise ValueError("CPU frequency policies are unavailable")
    old={}
    for p in policies:
        if target not in (p/"scaling_available_governors").read_text().split():
            raise ValueError(f"{target} is unsupported by {p.name}")
        old[str(p/"scaling_governor")]=(p/"scaling_governor").read_text().strip()
    # Save the original values before writing; user can recover after failure.
    path=state()/"governor-previous.json"
    atomic_write(path,json.dumps(old))
    for name in old:
        subprocess.run(["sudo","tee",name],input=target+"\n",text=True,check=True,timeout=30)
    print("Runtime-only CPU governor applied; reboot resets it. Use sd power --select restore --apply.")

def governor_restore():
    path=state()/"governor-previous.json"
    old=json.loads(path.read_text())
    if not isinstance(old,dict): raise ValueError("Invalid governor backup")
    for name,value in old.items():
        if not re.fullmatch(r"/sys/devices/system/cpu/cpufreq/policy[0-9]+/scaling_governor",name) or not re.fullmatch(r"[a-z0-9_]+",value):
            raise ValueError("Invalid governor backup")
        if value not in (Path(name).parent/"scaling_available_governors").read_text().split():
            raise ValueError("Previous governor is unsupported")
    for name,value in old.items():
        subprocess.run(["sudo","tee",name],input=value+"\n",text=True,check=True,timeout=30)
    print("Restored saved CPU governors.")

def network_manager(*args):
    execute(["nmcli", *args], interactive=True)

def wifi_connect(value):
    ssid = required(value, "Wi-Fi SSID")
    if ssid.startswith("-"): raise ValueError("Invalid SSID")
    network_manager("--ask","device","wifi","connect",ssid)

def hotspot(value):
    name = required(value, "hotspot SSID")
    if name.startswith("-"): raise ValueError("Invalid SSID")
    # NetworkManager generates a password; display it only in the user's own terminal.
    network_manager("--ask","device","wifi","hotspot","ssid",name)
    print("View generated credentials locally using nmcli device wifi show-password.")
    print("May disrupt the current Wi-Fi connection.")

def connection_name(value):
    name=required(value,"connection name")
    if name.startswith("-"): raise ValueError("Invalid connection name")
    return name

def iface(value):
    v = token(value, "interface name")
    if not re.fullmatch(r"[A-Za-z0-9_.-]{1,15}",v):
        raise ValueError("Invalid interface name")
    return v

def bt(value, operation):
    addr = required(value,"Bluetooth MAC address")
    if not re.fullmatch(r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}",addr):
        raise ValueError("Invalid Bluetooth MAC address")
    execute(["bluetoothctl",operation,addr],interactive=True)

def known_hosts():
    path = Path.home()/".ssh/config"
    if not path.is_file():
        print("No ~/.ssh/config; add Host entries using your editor.")
        return
    for line in path.read_text().splitlines():
        if line.strip().lower().startswith("host "):
            print(line.strip())

def ssh_connect(value):
    host = token(value,"SSH Host alias or user@host")
    if "/" in host or host.startswith("-"):
        raise ValueError("Invalid SSH destination")
    execute(["ssh","--",host],interactive=True)

def gps_points(seconds):
    deadline = time.monotonic()+seconds
    with socket.create_connection(("127.0.0.1",2947),timeout=min(seconds,5)) as sock:
        sock.sendall(b'?WATCH={"enable":true,"json":true};\n')
        buf = b""
        while time.monotonic()<deadline:
            sock.settimeout(max(.01,min(1,deadline-time.monotonic())))
            try:
                chunk=sock.recv(4096)
            except socket.timeout:
                continue
            if not chunk: break
            buf+=chunk
            while b"\n" in buf:
                line,buf=buf.split(b"\n",1)
                try:
                    obj=json.loads(line)
                    lat,lon=obj.get("lat"),obj.get("lon")
                    if (obj.get("class")=="TPV" and obj.get("mode",0)>=2
                        and type(lat) in (int,float) and type(lon) in (int,float)
                        and math.isfinite(lat) and math.isfinite(lon)
                        and -90<=lat<=90 and -180<=lon<=180):
                        yield obj
                except (ValueError,TypeError):
                    continue
            if len(buf)>65536: raise ValueError("GPSD input exceeds limit")

def gps_fix():
    points=gps_points(15)
    try:
        point=next(points,None)
        if point is None: raise ValueError("No GPSD fix; check module, antenna and device")
        print(json.dumps(point,indent=2))
    finally:
        points.close()

def gps_record(value):
    try: seconds=int(required(value,"recording duration in seconds (1–3600)"))
    except ValueError: raise ValueError("Recording duration must be 1–3600 seconds") from None
    if not 1<=seconds<=3600: raise ValueError("Recording duration must be 1–3600 seconds")
    root=ET.Element("gpx",{"version":"1.1","creator":"SimplyDeck","xmlns":"http://www.topografix.com/GPX/1/1"})
    seg=ET.SubElement(ET.SubElement(root,"trk"),"trkseg")
    try:
        for point in gps_points(seconds):
            el=ET.SubElement(seg,"trkpt",lat=str(point["lat"]),lon=str(point["lon"]))
            if type(point.get("altHAE")) in (int,float) and math.isfinite(point["altHAE"]):
                ET.SubElement(el,"ele").text=str(point["altHAE"])
            if isinstance(point.get("time"),str):
                ET.SubElement(el,"time").text=point["time"]
    except KeyboardInterrupt:
        print("Saving recorded points.")
    if not len(seg): raise ValueError("No valid GPS fixes recorded")
    path=data()/"tracks"/(dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S-%f")+".gpx")
    atomic_write(path,ET.tostring(root,encoding="unicode"))
    print(f"Saved {len(seg)} points privately: {path}")

def mesh(command, value):
    # Explicit stable serial endpoint avoids auto-opening arbitrary USB devices.
    device, sep, message = required(value,"stable serial path (and message for send)").partition(" ")
    allowed={p["stable_path"] for p in serial_devices()}
    if device not in allowed: raise ValueError("Select an attached stable path from sd hardware")
    args=["simplydeck-meshtastic","--port",device]
    if command=="send":
        if not sep or not message.strip(): raise ValueError("Supply device path followed by text")
        args += ["--sendtext",message]
    else: args += [("--nodes" if command=="nodes" else "--info")]
    execute(args,timeout=45)

def readings(prefix):
    path=config_path()
    providers,_=parse(path.read_text() if path.exists() else DEFAULT)
    targeted=[p for p in providers if any(c.startswith(prefix) for c in p.capabilities)]
    if not targeted:
        raise ValueError("No matching configured providers. Use sd apps and simplydeck-config.")
    samples={}; failures={}
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=min(8,len(targeted))) as pool:
        for p,f in zip(targeted,[pool.submit(invoke,p) for p in targeted]):
            try: samples[p.id]={r.capability:r for r in f.result()}
            except (OSError,ValueError,RuntimeError,TimeoutError,subprocess.SubprocessError) as e: failures[p.id]=str(e)
    for cap,row in choose(targeted,samples,time.time()).items():
        if cap.startswith(prefix):
            r=row["reading"]
            print(f"{cap}: {str(r.value)+' '+r.unit if r else 'unavailable'} [{row['quality']}; {row['source']}{'; SIMULATED' if row['simulated'] else ''}]")
    if failures: print("Provider failures:",json.dumps(failures))
    if not any(samples.values()): raise ValueError("No provider samples returned")

def serial_read(value):
    device,sep,baud=required(value,"stable serial path and optional baud").partition(" ")
    if device not in {p["stable_path"] for p in serial_devices()}: raise ValueError("Unknown stable serial device")
    baud=int(baud) if sep else 115200
    if not 1200<=baud<=4000000: raise ValueError("Invalid baud")
    try: import serial
    except ImportError: raise ValueError("Install Arduino or radio module first") from None
    print("Opening serial may reset the board. Reading for 10 seconds.")
    with serial.Serial(device,baud,timeout=1) as port:
        end=time.monotonic()+10
        while time.monotonic()<end:
            raw=port.read_until(size=4096)
            if raw: print(repr(raw.decode(errors="replace").rstrip()))

def maps():
    folder=data()/"maps"
    if not folder.is_dir(): print("No local maps; use sd maps --select import --apply --value FILE")
    else:
        for p in sorted(folder.iterdir()):
            if p.is_file() and not p.is_symlink(): print(p.name,p.stat().st_size)

def map_import(value):
    src=Path(required(value,"local map file")).expanduser()
    if not src.is_file() or src.suffix.lower() not in (".gpkg",".mbtiles",".geojson",".gpx",".tif",".tiff",".qgz"):
        raise ValueError("Use an existing map in GPKG, MBTiles, GeoJSON, GPX, GeoTIFF or QGZ format")
    folder=data()/"maps"; folder.mkdir(parents=True,exist_ok=True,mode=0o700)
    dest=folder/src.name
    try:
        with src.open("rb") as inp, dest.open("xb") as out:
            os.fchmod(out.fileno(),0o600)
            try: shutil.copyfileobj(inp,out)
            except BaseException:
                dest.unlink(missing_ok=True); raise
    except FileExistsError: raise ValueError("Map already exists; will not overwrite") from None
    print(dest)

def open_map(value):
    name=required(value,"local map filename")
    if Path(name).name!=name: raise ValueError("Enter a local map filename")
    path=data()/"maps"/name
    if not path.is_file() or path.is_symlink(): raise ValueError("Map unavailable")
    execute(["qgis",path],interactive=True)

def notes_list():
    for p in sorted((data()/"notes").glob("*.md")):
        if p.is_file() and not p.is_symlink(): print(p.stem)

def note(value):
    name=required(value,"note name")
    if not re.fullmatch(r"[A-Za-z0-9 _-]{1,80}",name): raise ValueError("Use a simple note name")
    path=data()/"notes"/(name+".md")
    path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
    if not path.exists():
        with path.open("x") as f: os.fchmod(f.fileno(),0o600)
    if path.is_symlink(): raise ValueError("Refusing symlink note")
    editor=next((x for x in ("nvim","nano","vi") if shutil.which(x)),None)
    if not editor: raise ValueError("No terminal editor installed")
    execute([editor,str(path)],interactive=True)

def files(value):
    path=Path(value or str(Path.home())).expanduser()
    if not path.is_dir(): raise ValueError("Not a directory")
    for p in sorted(path.iterdir(),key=lambda p:p.name.lower()):
        print("d" if p.is_dir() else "f", repr(p.name))

def sync(value, apply):
    dest=required(value,"SSH alias:/absolute/remote/directory")
    if not re.fullmatch(r"[A-Za-z0-9_.@-]+:/[A-Za-z0-9_./-]+",dest) or dest.startswith("-"):
        raise ValueError("Use SSH alias:/absolute/remote/directory; no embedded shell or spaces")
    source=data()
    if not source.is_dir(): raise ValueError("No SimplyDeck local data")
    # Upload only explicit field artifacts; do not sync venvs, credentials or configuration.
    paths=[str(source/p) for p in ("notes","tracks","maps") if (source/p).is_dir() and not (source/p).is_symlink()]
    if not paths: raise ValueError("No notes, tracks or maps to sync")
    execute(["rsync","-rtv","--ignore-existing","--safe-links",*([] if apply else ["--dry-run"]),"--",*paths,dest.rstrip("/")+"/"],interactive=True)

def cleanup_preview():
    print("APT cached archives:")
    folder=Path("/var/cache/apt/archives")
    print(sum(p.stat().st_size for p in folder.glob("*.deb") if p.is_file()),"bytes")
    status()

def theme(value):
    color=required(value,"theme: green, amber, neutral")
    palette={"green":"32","amber":"33","neutral":"37"}
    if color not in palette: raise ValueError("Unknown theme")
    atomic_write(config_path().parent/"terminal-theme",color+"\n")
    print("Theme saved for SimplyDeck terminal header (sd theme --select banner).")

def shell_theme(enable):
    path=Path.home()/".bashrc"
    if path.is_symlink(): raise ValueError("Refusing to modify symlink .bashrc")
    previous=path.read_text() if path.exists() else ""
    block=("# BEGIN SimplyDeck terminal header\n"
           "if [[ $- == *i* && -t 1 ]] && command -v simplydeck >/dev/null 2>&1; then\n"
           "    simplydeck theme --select banner\n"
           "    PS1='[SimplyDeck \\u@\\h \\W]\\$ '\n"
           "fi\n# END SimplyDeck terminal header\n")
    begin,end="# BEGIN SimplyDeck terminal header","# END SimplyDeck terminal header"
    if begin in previous or end in previous:
        if previous.count(block)!=1 or previous.count(begin)!=1 or previous.count(end)!=1:
            raise ValueError("Existing managed block edited; inspect .bashrc manually")
        updated=previous if enable else previous.replace(block,"",1)
    else:
        if not enable: return
        updated=previous+("" if not previous or previous.endswith("\n") else "\n")+block
    if updated!=previous:
        backup=state()/("bashrc-"+dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
        atomic_write(backup,previous)
        atomic_write(path,updated)
        print(f"Shell configuration saved. Backup: {backup}. Applies to future Bash sessions.")

def banner():
    path=config_path().parent/"terminal-theme"
    color=path.read_text().strip() if path.is_file() else "green"
    ansi={"green":"32","amber":"33","neutral":"37"}.get(color,"32")
    print_logo(color=ansi)
    title="SIMPLYDECK  /  OFFLINE FIRST"
    print(f"\033[1;{ansi}m{title}\033[0m" if sys.stdout.isatty() else title)

def brightness(value):
    n=int(required(value,"brightness percentage (1–100)"))
    if not 1<=n<=100: raise ValueError("Brightness must be 1–100")
    execute(["brightnessctl","set",f"{n}%"])
