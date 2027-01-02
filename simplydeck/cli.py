"""SimplyDeck terminal control centre. No background services or GUI required."""
import argparse
from dataclasses import dataclass
import os
import sys
import subprocess
from typing import Callable

from . import toolops as o
from .menu import choose
from . import login, terminal_dashboard
from .config import config_path, parse, activate, rollback
from pathlib import Path
from .branding import print_logo


@dataclass(frozen=True)
class Action:
    label: str
    call: Callable
    changes: bool = False
    value: str = ""


def read(label, fn):
    return Action(label, lambda _: fn())


def change(label, fn):
    return Action(label, lambda _: fn(), True)


def parameter(label, fn, prompt, changes=False):
    return Action(label, fn, changes, prompt)


def command(label, *args, changes=False, interactive=False):
    return Action(label, lambda _: o.execute(args, interactive=interactive), changes)


def setup(label, action):
    return change(label, lambda: o.setup(action, "--apply"))


def checks(label, *commands):
    return read(label, lambda: o.seq(*commands))


# Each independently useful operation is opt-in. Labels describe side effects.
COMMANDS = {
    "doctor": ("System diagnostics and repair", {
        "check": read("Check installation, modules and configuration", lambda: o.setup("status")),
        "hardware": read("Discover local hardware without probing", o.hardware),
        "services": checks("Inspect user collector and failed system units", ["systemctl","--user","status","simplydeck-runtime.service","--no-pager"], ["systemctl","--failed","--no-pager"]),
        "repair": setup("Repair installed modules (backup first)", "repair"),
    }),
    "update": ("Software and firmware updates", {
        "preview": command("Preview Debian package upgrades", "apt-get","-s","--no-remove","upgrade"),
        "packages": change("Refresh package lists and upgrade without removals", o.apt_update),
        "application": change("Download and update from the official SimplyDeck repository", o.refresh_release),
        "local": setup("Reinstall SimplyDeck from local installed release", "update"),
        "firmware": read("Inspect Raspberry Pi bootloader version", lambda: o.execute(["rpi-eeprom-update"])),
        "firmware-stage": command("Stage Raspberry Pi EEPROM update for next reboot (no reboot now)", "sudo","rpi-eeprom-update","-a",changes=True,interactive=True),
        "rollback": setup("Roll back application release, not OS packages", "rollback"),
    }),
    "backup": ("Configuration backup and restoration", {
        "list": read("List private backups", o.backups),
        "create": setup("Back up user configuration and SQLite history", "backup"),
        "restore": parameter("Restore validated provider TOML (retains previous)", o.restore_config, "Backup directory name", True),
        "rollback": setup("Restore previous provider configuration", "config-rollback"),
    }),
    "power": ("Battery and power-saving profiles", {
        "status": read("Battery, CPU governor and system telemetry", o.power_status),
        "profiles": command("List available power profiles", "powerprofilesctl","list"),
        "set": parameter("Set a supported power profile", o.power_profile, "power-saver / balanced / performance", True),
        "governor": parameter("Set supported CPU governor until reboot (save previous)",o.governor,"Governor name",True),
        "restore": change("Restore CPU governor from saved values",o.governor_restore),
        "diagnostics": command("Open PowerTOP diagnostics (no automatic tuning)", "sudo","powertop", changes=True,interactive=True),
    }),
    "login": ("SimplyHost-themed local login and session chooser", {
        "enable": change("Enable themed local login chooser (backup existing profile)",login.enable),
        "disable": change("Remove managed local login chooser",login.disable),
        "status": read("Check local login configuration and GUI prerequisites",login.status),
        "choose": change("Choose no GUI or launch the themed Wayland session locally",login.choose_session),
    }),
    "dashboard": ("Shared configurable terminal and graphical monitoring", {
        "terminal": read("Open live terminal dashboard (Esc returns to shell)", terminal_dashboard.terminal),
        "snapshot": read("Print configured monitoring cards once", terminal_dashboard.snapshot),
        "gui": command("Open native Qt dashboard in the current graphical session", "simplydeck-launch", changes=True, interactive=True),
        "config": read("Show configuration and example paths", lambda: print(config_path(), config_path().with_name("config.dashboard.example.toml"), sep="\n")),
        "validate": parameter("Validate monitoring and login configuration", lambda v: (parse(Path(v).expanduser().read_text()), print("Configuration OK")), "TOML file"),
        "apply": parameter("Activate validated TOML (retains previous configuration)", lambda v: (activate(config_path(),Path(v).expanduser().read_text()), print("Configuration applied")), "TOML file", True),
        "rollback": change("Restore previous validated TOML configuration", lambda: rollback(config_path())),
    }),
    "desktop": ("Wayland and dashboard management", {
        "status": checks("Inspect Wayland session and outputs", ["loginctl","session-status","--no-pager"], ["wlr-randr"]),
        "start": command("Start Labwc from a local graphical-capable console", "dbus-run-session","labwc",changes=True,interactive=True),
        "dashboard": command("Launch native dashboard in the current session", "simplydeck-launch",changes=True,interactive=True),
        "configure": change("Manage desktop and autostart modules in setup", o.setup_menu),
    }),
    "clean": ("Safe storage cleanup", {
        "preview": read("Show disk usage and cached APT archive size", o.cleanup_preview),
        "apt": command("Clear downloaded APT archives only (not packages/data)", "sudo","apt-get","clean",changes=True,interactive=True),
    }),
    "status": ("Live system resource monitor", {
        "snapshot": read("CPU temperature, load, memory, uptime and disk", o.status),
        "live": read("Refresh system telemetry every three seconds; Ctrl+C exits", o.live),
        "processes": command("Open interactive process monitor", "top",interactive=True),
    }),
    "wifi": ("Wi-Fi connection manager (NetworkManager)", {
        "status": command("Show Wi-Fi device status", "nmcli","device","status"),
        "scan": command("List nearby Wi-Fi networks", "nmcli","device","wifi","list"),
        "connect": parameter("Connect to Wi-Fi; password requested by NetworkManager", o.wifi_connect, "Wi-Fi SSID",True),
    }),
    "network": ("Network diagnostics", {
        "addresses": checks("Show interfaces, routes and listening sockets", ["ip","-brief","address"], ["ip","route"], ["ss","-lntu"]),
        "dns": parameter("Resolve a hostname using system DNS", lambda v:o.execute(["getent","ahosts",o.token(v,"hostname")]),"Hostname"),
        "ping": parameter("Send four connectivity probes", lambda v:o.execute(["ping","-c","4","-W","2","--",o.token(v,"host")]),"Destination hostname or IP"),
    }),
    "vpn": ("WireGuard VPN management", {
        "status": command("Show WireGuard interfaces (may require sudo)", "sudo","wg","show",interactive=True),
        "up": parameter("Start an existing WireGuard profile", lambda v:o.execute(["sudo","wg-quick","up",o.iface(v)],interactive=True),"Existing interface name",True),
        "down": parameter("Stop WireGuard profile (may disconnect SSH)", lambda v:o.execute(["sudo","wg-quick","down",o.iface(v)],interactive=True),"Existing interface name",True),
    }),
    "hotspot": ("Portable Wi-Fi hotspot (NetworkManager)", {
        "status": command("Show active network connections", "nmcli","connection","show","--active"),
        "start": parameter("Start hotspot (may disconnect Wi-Fi/SSH)",o.hotspot,"Hotspot SSID",True),
        "stop": parameter("Stop named hotspot (may disconnect clients)",lambda v:o.network_manager("connection","down","id",o.connection_name(v)),"Hotspot connection name",True),
    }),
    "ssh": ("Saved SSH connections", {
        "list": read("List SSH aliases from ~/.ssh/config",o.known_hosts),
        "connect": parameter("Open SSH connection using existing authentication",o.ssh_connect,"SSH alias or user@host"),
    }),
    "bluetooth": ("Bluetooth device manager", {
        "list": command("List known Bluetooth devices", "bluetoothctl","devices"),
        "scan": command("Scan for 10 seconds", "bluetoothctl","--timeout","10","scan","on"),
        "pair": parameter("Pair explicit Bluetooth MAC address",lambda v:o.bt(v,"pair"),"Bluetooth MAC address",True),
        "connect": parameter("Connect explicit Bluetooth MAC address",lambda v:o.bt(v,"connect"),"Bluetooth MAC address",True),
        "disconnect": parameter("Disconnect explicit Bluetooth MAC address",lambda v:o.bt(v,"disconnect"),"Bluetooth MAC address",True),
    }),
    "hardware": ("Connected hardware discovery", {
        "discover": read("List USB, serial, I2C, GPIO and power endpoints",o.hardware),
        "kernel": command("Inspect recent kernel journal", "journalctl","-k","-n","50","--no-pager"),
    }),
    "gps": ("GPS position and route recording", {
        "fix": read("Read current GPSD fix (up to 15 seconds)",o.gps_fix),
        "record": parameter("Record local GPX route; no upload",o.gps_record,"Recording duration in seconds (1–3600)",True),
    }),
    "mesh": ("Meshtastic messaging and nodes", {
        "nodes": parameter("Read mesh nodes from explicit USB radio",lambda v:o.mesh("nodes",v),"Stable serial path"),
        "info": parameter("Read settings from explicit USB radio",lambda v:o.mesh("info",v),"Stable serial path"),
        "send": parameter("Transmit a text message on configured mesh channel",lambda v:o.mesh("send",v),"Stable serial path followed by message",True),
    }),
    "sensors": ("Environmental sensor readings", {
        "environment": read("Sample configured environmental providers once",lambda:o.readings("environment.")),
        "motion": read("Sample configured IMU and motion providers once",lambda:o.readings("motion.")),
        "power": read("Sample configured power providers once",lambda:o.readings("power.")),
        "discover": read("List hardware endpoints (no bus probe)",o.hardware),
    }),
    "arduino": ("Arduino serial and development tools", {
        "devices": read("Discover stable USB serial ports",o.hardware),
        "serial": parameter("Open explicit serial port for 10 seconds; may reset board",o.serial_read,"Stable serial path [baud]",True),
        "cli": command("List boards with Arduino CLI, if installed", "arduino-cli","board","list"),
    }),
    "maps": ("Offline map management", {
        "list": read("List locally imported maps",o.maps),
        "import": parameter("Copy a local map without overwriting",o.map_import,"Map file path",True),
        "open": parameter("Open local map in QGIS (Wayland)",o.open_map,"Local map filename",True),
    }),
    "weather": ("Local weather station readings", {
        "current": read("Read configured temperature, humidity, pressure and UV sensors",lambda:o.readings("environment.")),
        "hardware": read("Discover weather station interfaces",o.hardware),
    }),
    "radio": ("Radio device management", {
        "devices": read("Discover USB radio interfaces",o.hardware),
        "mesh": parameter("Query configured Meshtastic radio",lambda v:o.mesh("info",v),"Stable serial path"),
        "receive": parameter("Read serial data for 10 seconds; may reset device",o.serial_read,"Stable serial path [baud]",True),
    }),
    "notes": ("Offline notes and field journal", {
        "list": read("List private Markdown notes",o.notes_list),
        "edit": parameter("Create or edit a local note",o.note,"Note name",True),
    }),
    "files": ("Terminal file manager", {
        "list": parameter("List an explicit directory",o.files,"Directory path"),
        "browse": command("Open terminal file manager", "ranger",interactive=True),
        "home": read("List home directory",lambda:o.files(None)),
    }),
    "sync": ("SimplyHost data synchronization", {
        "preview": parameter("Preview upload of notes, routes and maps without overwrites",lambda v:o.sync(v,False),"SSH alias:/absolute/remote/directory"),
        "upload": parameter("Upload new field artifacts, never overwrite or delete",lambda v:o.sync(v,True),"SSH alias:/absolute/remote/directory",True),
    }),
    "security": ("Optional YubiKey management", {
        "list": command("List YubiKeys", "ykman","list"),
        "fido": command("List FIDO authenticators", "fido2-token","-L"),
        "info": command("Read YubiKey information", "ykman","info"),
    }),
    "apps": ("Modular application installer", {
        "list": command("List installable modules",sys.executable,"-I",o.ROOT/"install/setup.py","--list"),
        "manage": change("Install, remove or repair modules via shared menu",o.setup_menu),
        "status": read("Show installed modules",lambda:o.setup("status")),
    }),
    "display": ("Screen brightness and configuration", {
        "outputs": command("List Wayland outputs", "wlr-randr"),
        "brightness": command("Show current brightness devices", "brightnessctl","--list"),
        "set": parameter("Set brightness (1–100%; never completely off)",o.brightness,"Brightness percent",True),
    }),
    "theme": ("Terminal appearance and customization", {
        "banner": read("Display SimplyDeck terminal header",o.banner),
        "enable": change("Install managed header and prompt in Bash (backup first)",lambda:o.shell_theme(True)),
        "disable": change("Remove managed Bash header and prompt",lambda:o.shell_theme(False)),
        "set": parameter("Save terminal header color",o.theme,"green / amber / neutral",True),
    }),
}


def run_command(name, picks, *, apply=False, dry=False, value=None, interactive=False):
    actions=COMMANDS[name][1]
    if any(p not in actions for p in picks):
        raise ValueError(f"Unknown action; available: {', '.join(actions)}")
    picks=list(dict.fromkeys(picks))
    value_actions=[p for p in picks if actions[p].value]
    if value is not None and len(value_actions)!=1:
        raise ValueError("--value requires exactly one parameterized action")
    if not interactive and not dry and value_actions and value is None and any(apply or not actions[p].changes for p in value_actions):
        raise ValueError("This action requires --value")
    failed=False
    if interactive and picks and sys.stdout.isatty() and sys.stderr.isatty():
        print_logo(sys.stderr)
        print(f" SIMPLYDECK / {name.upper()}", file=sys.stderr)
    for key in picks:
        action=actions[key]
        if dry or (action.changes and not (apply or interactive)):
            print(f"PLAN: {name}/{key}: {action.label}" + (" (requires --apply)" if action.changes else ""))
            continue
        if action.changes and os.geteuid()==0:
            print("Run as the intended normal user; privileged operations invoke sudo explicitly.",file=sys.stderr)
            failed=True; continue
        if interactive and action.changes:
            confirm=choose([("no","Cancel / skip"),("yes",action.label)],"Confirm action",multiple=False)
            if confirm!=["yes"]: continue
        try:
            arg=value
            if action.value and arg is None:
                if interactive: arg=input(action.value+": ")
                else: raise ValueError("--value required")
            action.call(arg)
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
            print(f"{name}/{key}: {exc}",file=sys.stderr)
            failed=True
        except KeyboardInterrupt:
            print("\nCancelled.")
            return 130
    return int(failed)


def main(argv=None):
    parser=argparse.ArgumentParser(prog="sd",description=__doc__)
    parser.add_argument("command",choices=list(COMMANDS),nargs="?")
    parser.add_argument("--select",action="append",help="Action ID(s), comma-separated; may repeat")
    parser.add_argument("--value",help="Parameter for one selected action")
    parser.add_argument("--list",action="store_true",help="List commands or actions")
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument("--apply",action="store_true",help="Explicitly allow selected changing actions")
    mode.add_argument("--dry-run",action="store_true",help="Print selected actions without execution")
    args=parser.parse_args(argv)
    if args.list:
        if args.command:
            for key,act in COMMANDS[args.command][1].items(): print(f"{key}: {act.label}")
        else:
            for key,(label,_) in COMMANDS.items(): print(f"{key}: {label}")
        return 0
    if not args.command and any((args.select,args.value,args.apply,args.dry_run)):
        parser.error("Specify a command with explicit options")
    if args.command and args.select:
        return run_command(args.command,[p for a in args.select for p in a.split(",") if p],
                           apply=args.apply,dry=args.dry_run,value=args.value)
    if args.select or args.value is not None or args.apply or args.dry_run:
        parser.error("Explicit options require --select")
    if args.command:
        name=args.command
        picks=choose([(key,act.label) for key,act in COMMANDS[name][1].items()],name)
        return run_command(name,picks or [],interactive=True)
    while True:
        names=choose([(key,f"{key:12} {label}") for key,(label,_) in COMMANDS.items()],"Control center",multiple=False)
        if not names: return 0
        name=names[0]
        picks=choose([(key,act.label) for key,act in COMMANDS[name][1].items()],name)
        if picks:
            run_command(name,picks,interactive=True)
            input("Press Enter to return to control center...")


if __name__=="__main__":
    try:
        sys.exit(main())
    except (OSError,ValueError,RuntimeError) as exc:
        sys.exit(f"SimplyDeck: {exc}")
    except (KeyboardInterrupt,EOFError):
        sys.exit(130)
