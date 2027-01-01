"""Normal-user SimplyDeck setup: selectable modules, recovery and status."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT))
from catalog import MODULES, PRESETS, resolve, packages
from simplydeck.config import atomic_write, activate, config_path, parse, rollback
from simplydeck.discovery import serial_devices

PREFIX = Path("/opt/simplydeck")
MARK = "# SimplyDeck managed defaults v1"
BEGIN = "# BEGIN SimplyDeck dashboard autostart"
END = "# END SimplyDeck dashboard autostart"
BLOCK = f"{BEGIN}\nsimplydeck-launch &\n{END}\n"
FONT_URL = "https://github.com/ryanoasis/nerd-fonts/releases/download/v3.5.1/JetBrainsMono.tar.xz"
FONT_HASH = "04d5e8f903693f9dd13e16f867e994834e681eb3c72c0d337a770dcda09010cf"
FONT_FILES = tuple(f"JetBrainsMonoNerdFontMono-{style}.ttf" for style in ("Regular", "Bold", "Italic", "BoldItalic"))
NVIM_URL = "https://raw.githubusercontent.com/pchrisoc/simplyhost/fcda07048dd9376e4f018995b3f91493c70962fe/scripts/nvim.sh"
NVIM_BLOB = "7f6cc82a0a7956fe70581c8a5f92f647a18dc05e"


def xdg(which, default):
    return Path(os.environ.get(f"XDG_{which}_HOME") or Path.home()/default)


def installed(prefix=PREFIX):
    path = prefix/"current/profiles"
    if not path.is_file():
        return []
    return resolve(path.read_text().split())


def select(current, profile=None, modules=(), action="install"):
    if action == "remove":
        if not current:
            raise ValueError("No installed release")
        removed = set(modules)
        if not removed or "base" in removed or removed-set(current):
            raise ValueError("Select installed optional modules to remove; base cannot be removed")
        remaining = [m for m in current if m not in removed]
        result = resolve(remaining)
        if removed.intersection(result):
            raise ValueError("Other selected modules still require: " + ", ".join(sorted(removed.intersection(result))))
        return result
    if profile and profile not in PRESETS:
        raise ValueError("Unknown preset")
    additions = PRESETS[profile] if profile else []
    return resolve([*(current or []), *additions, *modules])


def run(args, **kwargs):
    print("+", " ".join(map(str, args)), flush=True)
    return subprocess.run([str(a) for a in args], check=True, **kwargs)


class Terminal:
    def __init__(self):
        self.reader = open("/dev/tty", "r", buffering=1)
        try:
            self.writer = open("/dev/tty", "w", buffering=1)
        except OSError:
            self.reader.close()
            raise

    def write(self, value): return self.writer.write(value)
    def flush(self): return self.writer.flush()
    def readline(self): return self.reader.readline()
    def fileno(self): return self.reader.fileno()
    def close(self):
        self.writer.close()
        self.reader.close()


def tty():
    try:
        return Terminal()
    except OSError:
        return None


def system_install(modules, action, terminal=None):
    args = ["bash", HERE/"install.sh", "--apply"]
    if action == "rollback":
        args.append("--rollback")
    elif action == "remove":
        args.append("--deselect-only")
    args.extend(f"--profile={m}" for m in modules)
    if not shutil.which("sudo"):
        raise RuntimeError("sudo is required for system setup. Ask an administrator to install sudo and grant access.")
    sudo = ["sudo"] if terminal else ["sudo", "-n"]
    run([*sudo, *args], stdin=terminal.reader if terminal else subprocess.DEVNULL)


def ensure_new(path, content):
    # Existing user files (even empty or symlinked) are not replaced.
    if path.exists() or path.is_symlink():
        print(f"Preserved existing {path}")
        return
    atomic_write(path, content)
    print(f"Created {path}")


DASHBOARD_ENTRY = "[Desktop Entry]\nType=Application\nName=SimplyDeck Dashboard\nExec=simplydeck-launch\nTerminal=false\n"

def remove_exact(path, content):
    if path.is_file() and not path.is_symlink() and path.read_text() == content:
        path.unlink()
        print(f"Removed unchanged managed file {path}")


def reconcile_autostart(path, enabled):
    if path.is_symlink():
        raise ValueError(f"Refusing to edit symlink: {path}")
    old = path.read_text() if path.exists() else ""
    if BEGIN in old or END in old:
        if old.count(BLOCK) != 1 or old.count(BEGIN) != 1 or old.count(END) != 1:
            raise ValueError(f"Edited or ambiguous managed block in {path}; inspect manually")
        new = old if enabled else old.replace(BLOCK, "", 1)
    elif enabled:
        new = old + ("" if not old or old.endswith("\n") else "\n") + BLOCK
    else:
        return
    if new != old:
        mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
        atomic_write(path, new)
        path.chmod(mode)


def download(url, destination):
    run(["curl", "--retry", "4", "--retry-all-errors", "--connect-timeout", "15",
         "--max-time", "180", "-fsSL", url, "-o", destination])


def font_install():
    target = xdg("DATA", ".local/share")/"fonts/SimplyDeck-JetBrainsMono"
    if target.is_symlink():
        raise ValueError(f"Refusing font directory symlink: {target}")
    if all((target/f).is_file() and not (target/f).is_symlink() and (target/f).stat().st_size > 100_000 for f in FONT_FILES):
        run(["fc-cache", "-f", target])
        return
    with tempfile.TemporaryDirectory() as td:
        archive = Path(td)/"font.tar.xz"
        download(FONT_URL, archive)
        if hashlib.sha256(archive.read_bytes()).hexdigest() != FONT_HASH:
            raise ValueError("Nerd Font checksum mismatch")
        with tarfile.open(archive, "r:xz") as tf:
            members = {Path(m.name).name: m for m in tf if m.isfile()}
            if not all(f in members and members[f].size < 5_000_000 for f in FONT_FILES):
                raise ValueError("Font archive missing required files")
            target.mkdir(parents=True, exist_ok=True)
            for name in FONT_FILES:
                dest = target/name
                if dest.exists() or dest.is_symlink():
                    if dest.is_symlink() or not dest.is_file():
                        raise ValueError(f"Invalid existing font file: {dest}")
                    continue
                with tf.extractfile(members[name]) as src, dest.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
    run(["fc-cache", "-f", target])


def nvim_install():
    with tempfile.TemporaryDirectory() as td:
        script = Path(td)/"nvim.sh"
        download(NVIM_URL, script)
        data = script.read_bytes()
        git_hash = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
        if git_hash != NVIM_BLOB:
            raise ValueError("Pinned SimplyHost installer content mismatch")
        run(["bash", script, "--no-launch"], stdin=subprocess.DEVNULL)


MESH_VERSION = "2.7.11"

def mesh_paths():
    return xdg("DATA", ".local/share")/"simplydeck/venvs", Path.home()/".local/bin/simplydeck-meshtastic"

def managed_mesh_link(link, directory):
    return link.is_symlink() and link.resolve().is_relative_to(directory.resolve()) and link.resolve().name == "meshtastic"

def mesh_install():
    directory, link = mesh_paths()
    if directory.is_symlink():
        raise ValueError(f"Refusing venv directory symlink: {directory}")
    if link.exists() and not managed_mesh_link(link, directory) or link.is_symlink() and not managed_mesh_link(link, directory):
        raise ValueError(f"Preserving existing command: {link}")
    if managed_mesh_link(link, directory) and link.exists():
        py = link.resolve().parent/"python"
        check = subprocess.run([str(py), "-c", f"import importlib.metadata as m; assert m.version('meshtastic') == '{MESH_VERSION}'"], capture_output=True)
        if check.returncode == 0: return
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    versioned = Path(tempfile.mkdtemp(prefix=f"meshtastic-{MESH_VERSION}-", dir=directory))
    try:
        run(["/usr/bin/python3","-m","venv",versioned])
        run([versioned/"bin/python","-m","pip","install","--retries","4","--only-binary=:all:",f"meshtastic=={MESH_VERSION}"])
        run([versioned/"bin/python","-c",f"import importlib.metadata as m; assert m.version('meshtastic') == '{MESH_VERSION}'"])
        executable = versioned/"bin/meshtastic"
        if not executable.is_file(): raise ValueError("Meshtastic CLI missing")
        link.parent.mkdir(parents=True,exist_ok=True)
        pending = link.with_name(link.name+f".new-{os.getpid()}")
        pending.symlink_to(executable)
        os.replace(pending,link)
    except BaseException:
        shutil.rmtree(versioned)
        raise
    print(f"Meshtastic CLI: {link}; hardware not opened.")

def mesh_remove():
    directory, link = mesh_paths()
    if managed_mesh_link(link, directory):
        link.unlink()
        print("Removed SimplyDeck Meshtastic command; venv retained for manual recovery.")


def backup():
    base = xdg("STATE", ".local/state")/"simplydeck/backups"
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    location = Path(tempfile.mkdtemp(prefix=time.strftime("%Y%m%d-%H%M%S-"), dir=base))
    # Keep only config and SQLite snapshots, no credentials or system network files.
    cfg = xdg("CONFIG", ".config")
    for name in ("simplydeck/config.toml", "simplydeck/config.previous.toml",
                 "simplydeck/installation.toml", "labwc/autostart", "labwc/menu.xml", "foot/foot.ini"):
        src = cfg/name
        if src.is_file():
            dest = location/name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(src, dest)
            dest.chmod(0o600)
    history = xdg("STATE", ".local/state")/"simplydeck/history.sqlite"
    if history.is_file():
        with sqlite3.connect(history.as_uri()+"?mode=ro", uri=True, timeout=5) as source, sqlite3.connect(location/"history.sqlite") as dest:
            source.backup(dest)
        (location/"history.sqlite").chmod(0o600)
    print(f"Private backup: {location}")
    return location


def write_state(selected, errors):
    content = "version = 1\nmodules = " + json.dumps(selected) + "\n"
    content += "failed = " + json.dumps(sorted(errors)) + "\n"
    atomic_write(xdg("CONFIG", ".config")/"simplydeck/installation.toml", content)


def user_setup(selected, action):
    cfg = xdg("CONFIG", ".config")
    errors = {}
    def task(name, fn):
        try:
            fn()
        except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as e:
            errors[name] = str(e)
            print(f"FAILED {name}: {e}", file=sys.stderr)
    task("config", lambda: ensure_new(config_path(), "version = 1\n"))
    task("example", lambda: ensure_new(cfg/"simplydeck/config.example.toml", (ROOT/"config/example.toml").read_text()))
    if "fonts" in selected and action not in {"remove","rollback"}:
        task("fonts", font_install)
    if "neovim" in selected and action not in {"remove","rollback"}:
        task("neovim", nvim_install)
    if "meshtastic" in selected and action != "remove":
        task("meshtastic", mesh_install)
    elif "meshtastic" not in selected:
        task("meshtastic-remove", mesh_remove)
    if "wayland" in selected:
        font = "JetBrainsMono Nerd Font Mono" if "fonts" in selected and "fonts" not in errors else "monospace"
        def foot_content(face):
            return f"{MARK}\n[main]\nfont={face}:size=12\npad=8x8\n"
        def configure_foot():
            path = cfg/"foot/foot.ini"
            if path.is_file() and not path.is_symlink() and path.read_text() in (foot_content("monospace"), foot_content("JetBrainsMono Nerd Font Mono")):
                if path.read_text() != foot_content(font): atomic_write(path, foot_content(font))
            else: ensure_new(path,foot_content(font))
        task("foot",configure_foot)
        menu = '<?xml version="1.0"?>\n<openbox_menu><menu id="root-menu" label="SimplyDeck">\n'
        menu += '<item label="Terminal"><action name="Execute" command="foot"/></item>\n'
        menu += '<item label="Applications"><action name="Execute" command="fuzzel"/></item>\n'
        if "desktop" in selected:
            menu += '<item label="SimplyDeck Dashboard"><action name="Execute" command="simplydeck-launch"/></item>\n'
        menu += '<item label="Exit"><action name="Exit"/></item></menu></openbox_menu>\n'
        task("labwc", lambda: ensure_new(cfg/"labwc/menu.xml", menu))
        if "desktop" in selected:
            task("dashboard-launcher", lambda: ensure_new(xdg("DATA",".local/share")/"applications/simplydeck-dashboard.desktop",
                DASHBOARD_ENTRY))
    if "desktop" not in selected:
        task("dashboard-launcher", lambda: remove_exact(xdg("DATA",".local/share")/"applications/simplydeck-dashboard.desktop", DASHBOARD_ENTRY))
    # Only managed autostart block is removed; never edit a display manager or login settings.
    task("autostart", lambda: reconcile_autostart(cfg/"labwc/autostart", "autostart" in selected))
    if "collector" in selected:
        for name in ("simplydeck-runtime.service","simplydeck-adapter@.service"):
            task(name, lambda n=name: ensure_new(cfg/"systemd/user"/n, (HERE/"systemd"/n).read_text()))
    if "collector" not in selected and (cfg/"systemd/user/simplydeck-runtime.service").exists():
        print("Collector deselected: stop/disable any running user units manually; unit files preserved.")
    if set(selected).intersection({"gps","radio","sensors","arduino","power"}):
        print("Read-only hardware discovery:", json.dumps(serial_devices(), indent=2))
        print("Configure exact device, permissions and provider using simplydeck-config; no bus probing or flashing.")
    task("installation-state", lambda: write_state(selected, errors))
    if errors:
        raise RuntimeError("System release may be installed, but user setup failed: " + ", ".join(errors) + ". Choose Repair to retry.")


def status():
    selected = installed()
    print("Selected system modules:", ", ".join(selected) or "none")
    print("User setup state:", xdg("CONFIG", ".config")/"simplydeck/installation.toml")
    print("Serial endpoints:", json.dumps(serial_devices(), indent=2))
    path = config_path()
    if path.exists():
        try:
            providers, retention = parse(path.read_text())
            print(f"Configuration valid; {len(providers)} enabled providers, retention {retention} days")
        except (ValueError, OSError) as e:
            print(f"Configuration invalid: {e}")
            return 1
    missing = []
    if selected:
        for package in packages(selected):
            result = subprocess.run(["dpkg-query","-W","-f=${db:Status-Status}",package],capture_output=True,text=True)
            if result.returncode != 0 or result.stdout != "installed": missing.append(package)
        if missing: print("Missing selected apt packages:", ", ".join(missing))
    for command in ("labwc","foot","fuzzel","nvim","simplydeck-launch","simplydeck-runtime","gpsd","wg"):
        print(f"{command}: {shutil.which(command) or 'not available'}")
    state = xdg("CONFIG", ".config")/"simplydeck/installation.toml"
    if state.is_file():
        import tomllib
        data = tomllib.loads(state.read_text())
        if data.get("version") != 1 or not isinstance(data.get("modules"), list) or not isinstance(data.get("failed"), list):
            raise ValueError("Invalid installation state; repair or restore a backup")
        if data.get("failed"):
            print("Incomplete modules:", ", ".join(data["failed"]))
            return 1
        if selected and data["modules"] != selected:
            print("System and user selections differ; rerun repair.")
            return 1
    elif selected:
        print("Normal-user setup state missing; run repair.")
        return 1
    return int(bool(missing))


def prompt(terminal, text):
    terminal.write(text); terminal.flush()
    answer = terminal.readline()
    if not answer:
        raise ValueError("Input closed")
    return answer.strip()


def choices(terminal, current, removing=False):
    items = [m for m in MODULES if m != "base" and (not removing or m in current)]
    for i, module in enumerate(items, 1):
        selected = "*" if module in current else " "
        terminal.write(f" {i:2}. [{selected}] {module:12} {MODULES[module]['label']}\n")
    raw = prompt(terminal,"Enter numbers separated by commas/spaces (blank = none): ")
    if not raw:
        return []
    try:
        indexes = [int(x) for x in re.split(r"[,\s]+", raw)]
        if any(i < 1 or i > len(items) for i in indexes):
            raise ValueError
        return list(dict.fromkeys(items[i-1] for i in indexes))
    except ValueError:
        raise ValueError("Invalid module selection") from None


def menu(terminal, current):
    terminal.write("\nSimplyDeck setup — no automatic login or network changes\n"
                   "1. Recommended SimplyDeck (portable graphical)\n2. Minimal (headless)\n"
                   "3. Desktop only\n4. Headless hardware\n5. Full standard modules\n"
                   "6. Custom / add individual modules\n7. Update selected modules\n8. Repair selected modules\n"
                   "9. Deselect modules (keep shared packages/data)\n10. Roll back application release\n"
                   "11. Status / hardware discovery\n12. Backup configuration and history\n13. Apply validated provider TOML\n14. Roll back provider TOML\n0. Exit\n")
    pick = prompt(terminal,"Choice: ")
    presets = {"1":"simplydeck","2":"minimal","3":"desktop","4":"headless","5":"full"}
    if pick in presets:
        extra = choices(terminal, current) if prompt(terminal,"Add optional modules? [y/N] ").lower()=="y" else []
        return "install", presets[pick], extra, None
    if pick == "6": return "install", None, choices(terminal,current), None
    if pick == "9": return "remove", None, choices(terminal,current,True), None
    if pick == "13": return "configure", None, [], Path(prompt(terminal,"Path to TOML file: ")).expanduser()
    actions = {"7":"update","8":"repair","10":"rollback","11":"status","12":"backup","14":"config-rollback","0":"exit"}
    if pick not in actions:
        raise ValueError("Invalid menu choice")
    return actions[pick], None, [], None


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--action", choices=["install","update","repair","remove","rollback","status","backup","configure","config-rollback"])
    ap.add_argument("--profile", choices=list(PRESETS))
    ap.add_argument("--modules", nargs="+", default=[], help="Module names (space or comma separated)")
    flag = ap.add_mutually_exclusive_group()
    flag.add_argument("--apply", action="store_true", help="Explicitly apply unattended plan")
    flag.add_argument("--dry-run", action="store_true")
    ap.add_argument("--config", type=Path)
    ap.add_argument("--list", action="store_true")
    args = ap.parse_args(argv)
    if args.list:
        for name, module in MODULES.items(): print(f"{name}: {module['label']}")
        return 0
    if os.geteuid() == 0:
        raise ValueError("Run as the intended normal user, not sudo")
    current = installed()
    terminal = tty()
    interactive = not any([args.action,args.profile,args.modules,args.apply,args.dry_run,args.config])
    try:
        if interactive:
            if not terminal:
                raise ValueError("No terminal. Use --profile simplydeck --dry-run or --apply")
            action, profile, modules, config = menu(terminal,current)
        else:
            action, profile, config = args.action or ("configure" if args.config else "install"), args.profile, args.config
            modules = [part for m in args.modules for part in m.split(",") if part]
        if action == "exit": return 0
        if action == "status": return status()
        if action in {"update","repair","rollback","remove"} and not current:
            raise ValueError("No existing installation; choose an install profile")
        if action in {"configure","config-rollback","backup","rollback"}:
            selected = current
        else:
            selected = select(current,profile,modules,action)
        if action == "configure":
            if config is None: raise ValueError("Specify --config FILE")
            text = config.read_text(); parse(text)
        print(f"Action: {action}; modules: {', '.join(selected)}")
        print("No hostname, user, login, Wi-Fi, firewall rules, or boot policies will be changed.")
        if action == "remove":
            print("Deselects modules, removes managed dashboard autostart if selected; packages, fonts, apps, provider config and history stay.")
        if not args.apply:
            if not interactive or args.dry_run:
                print("Dry run; no modifications. Use --apply to proceed.")
                if action in {"install","update","repair","remove"}:
                    run(["bash", HERE/"install.sh", "--dry-run", *(["--deselect-only"] if action == "remove" else []), *[f"--profile={m}" for m in selected]])
                return 0
            if prompt(terminal,"Apply this plan? [y/N] ").lower() != "y": return 0
        backup()
        if action == "backup": return 0
        if action == "config-rollback":
            rollback(config_path())
            print("Provider config rolled back.")
            return 0
        if action == "configure":
            activate(config_path(),text)
            print("Configuration applied; running runtime reloads it automatically.")
            return 0
        if action in {"install","update","repair","remove","rollback"}:
            if config_path().exists():
                parse(config_path().read_text())
            system_install(selected,action,terminal)
            user_setup(installed(),action)
            return status()
        return 0
    finally:
        if terminal: terminal.close()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        sys.exit(f"SimplyDeck: {exc}")
