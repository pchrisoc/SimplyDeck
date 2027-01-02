"""Opt-in manual-login chooser: local VT only, never SSH or the display manager."""
import importlib.util
import os
from pathlib import Path
import pwd
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

from .appearance import NAVY, foot_ini, linux_console_palette
from .branding import print_logo
from .config import atomic_write, load_preferences
from .menu import choose
from .telemetry import snapshot

BEGIN = "# BEGIN SimplyDeck local login v1"
END = "# END SimplyDeck local login v1"
GUI_BEGIN = "# BEGIN SimplyDeck graphical shell prompt v1"
GUI_END = "# END SimplyDeck graphical shell prompt v1"
PROMPT = r"PS1='\[\e[1;36m\]\u@\h \[\e[34m\]\w \[\e[32m\]\$\[\e[0m\] '"
PROFILE_NAMES = (".bash_profile", ".bash_login", ".profile")
LOGIN_MODES = (("terminal", "No GUI — continue in terminal (low power)"),
               ("gui", "GUI — launch SimplyDeck Wayland dashboard"))


def state_dir():
    return Path(os.environ.get("XDG_STATE_HOME", Path.home()/".local/state"))/"simplydeck/login-backups"


def session_dir():
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home()/".config"))/"simplydeck/login-session-v1"


def profile_path(home):
    return next((home/n for n in PROFILE_NAMES if (home/n).exists() or (home/n).is_symlink()), home/".profile")


def account():
    return pwd.getpwuid(os.getuid()).pw_name


def local_vt():
    if any(os.environ.get(k) for k in ("SSH_CONNECTION","SSH_TTY","SSH_CLIENT","DISPLAY","WAYLAND_DISPLAY")):
        return False
    try:
        return sys.stdin.isatty() and sys.stdout.isatty() and bool(re.fullmatch(r"/dev/tty[1-9][0-9]*", os.ttyname(sys.stdin.fileno())))
    except OSError:
        return False


def login_block(user):
    # .profile may also be read by POSIX shells; use only POSIX guards.
    return (BEGIN + "\n"
        "if [ -n \"${BASH_VERSION:-}\" ] && [ -z \"${SIMPLYDECK_LOGIN_SHOWN:-}\" ] &&\n"
        "   [ -z \"${SSH_CONNECTION:-}${SSH_TTY:-}${SSH_CLIENT:-}${DISPLAY:-}${WAYLAND_DISPLAY:-}\" ] &&\n"
        f"   [ \"$(id -un)\" = {shlex.quote(user)} ] && [ \"$(tty 2>/dev/null)\" = /dev/tty1 ]; then\n"
        "    case $- in *i*)\n"
        "      export SIMPLYDECK_LOGIN_SHOWN=1\n"
        "      if command -v simplydeck >/dev/null 2>&1; then\n"
        "        simplydeck login --select choose --apply || printf '%s\\n' 'SimplyDeck chooser stopped; continuing in terminal.' >&2\n"
        "      fi\n"
        f"      {PROMPT}\n"
        "    ;; esac\n"
        "fi\n" + END + "\n")


GUI_BLOCK = (GUI_BEGIN + "\n"
    "if [[ $- == *i* && ${SIMPLYDECK_GUI_SESSION:-} == 1 ]]; then\n"
    f"  {PROMPT}\n"
    "fi\n" + GUI_END + "\n")


def edit_block(path, block, begin, end, enable):
    """Plan an exact marked edit; refuse modified blocks and symbolic links."""
    if path.is_symlink():
        raise ValueError(f"Refusing to modify symlink {path}")
    old = path.read_text() if path.exists() else ""
    if begin in old or end in old:
        if old.count(block) != 1 or old.count(begin) != 1 or old.count(end) != 1:
            raise ValueError(f"Managed block in {path} was edited; inspect manually")
        new = old if enable else old.replace(block, "", 1)
    elif enable:
        new = old + ("" if not old or old.endswith("\n") else "\n") + block
    else:
        new = old
    return old, new


def save_edit(path, old, new):
    if old == new:
        return
    base = state_dir()
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    backup = Path(tempfile.mkdtemp(prefix="login-", dir=base))/path.name
    atomic_write(backup, old)
    mode = path.stat().st_mode & 0o777 if path.exists() else 0o600
    atomic_write(path, new)
    path.chmod(mode)
    print(f"Updated {path}; backup: {backup}")


def gui_ready():
    missing = [name for name in ("labwc", "foot", "fuzzel", "simplydeck-launch") if not shutil.which(name)]
    if not os.environ.get("DBUS_SESSION_BUS_ADDRESS") and not shutil.which("dbus-run-session"):
        missing.append("dbus-run-session")
    if not any(importlib.util.find_spec(name) for name in ("PySide6","PyQt6")):
        missing.append("Qt Python binding")
    return missing


def gui_files(directory):
    """Dedicated login session, leaving normal Labwc and Foot configs untouched."""
    # Fontconfig falls back when the optional SimplyHost fonts module is absent.
    font = "JetBrainsMono Nerd Font Mono"
    foot = shlex.join(["foot", "--config="+str(directory/"foot.ini")])
    launcher = shlex.join(["fuzzel", "--config="+str(directory/"fuzzel.ini")])
    rc = ET.Element("labwc_config")
    keyboard = ET.SubElement(rc,"keyboard")
    ET.SubElement(keyboard,"default")
    for key, command in (("W-Return",foot),("W-Space",launcher)):
        ET.SubElement(ET.SubElement(keyboard,"keybind",key=key),"action",name="Execute",command=command)
    menu = ET.Element("openbox_menu")
    root = ET.SubElement(menu,"menu",id="root-menu",label="SimplyDeck")
    for label, command in (("Terminal",foot),("Applications",launcher),("SimplyDeck Dashboard","simplydeck-launch")):
        ET.SubElement(ET.SubElement(root,"item",label=label),"action",name="Execute",command=command)
    ET.SubElement(ET.SubElement(root,"item",label="Exit to terminal"),"action",name="Exit")
    for el in (rc,menu): ET.indent(el)
    theme = "\n".join(f"{key}: {value}" for key,value in {
        "window.active.title.bg.color":NAVY["panel"], "window.inactive.title.bg.color":NAVY["deep"],
        "window.active.label.text.color":NAVY["fg"], "window.inactive.label.text.color":NAVY["muted"],
        "window.active.border.color":NAVY["border"], "window.inactive.border.color":NAVY["deep"],
        "menu.items.bg.color":NAVY["panel"], "menu.items.text.color":NAVY["fg"],
        "menu.items.active.bg.color":NAVY["highlight"], "menu.items.active.text.color":NAVY["fg"],
        "menu.separator.color":NAVY["border"], "osd.bg.color":NAVY["panel"],
        "osd.label.text.color":NAVY["fg"], "osd.border.color":NAVY["border"],
    }.items())+"\n"
    def rgba(name): return NAVY[name].lstrip("#").lower()+"ff"
    fuzzel = f"[main]\nfont={font}:size=12\nterminal={foot}\n\n[colors]\n"
    fuzzel += "\n".join(f"{key}={rgba(value)}" for key,value in {
        "background":"panel","text":"fg","match":"cyan","selection":"highlight",
        "selection-text":"fg","selection-match":"cyan","border":"border",
    }.items())+"\n"
    # Labwc runs this only after the Wayland server is ready.
    autostart = "#!/bin/sh\ncommand -v swaybg >/dev/null 2>&1 && swaybg -c '"+NAVY["bg"]+"' &\nsimplydeck-launch &\n"
    return {"rc.xml":ET.tostring(rc,encoding="unicode")+"\n",
            "menu.xml":ET.tostring(menu,encoding="unicode")+"\n",
            "autostart":autostart,"themerc-override":theme,"foot.ini":foot_ini(font),"fuzzel.ini":fuzzel}


def configure_session():
    directory=session_dir()
    files=gui_files(directory)
    # Dedicated files are not silently overwritten, even on a repeated install.
    for name, text in files.items():
        path=directory/name
        if path.is_symlink() or (path.exists() and path.read_text()!=text):
            raise ValueError(f"Dedicated session file already customized: {path}; preserve it or move it before regeneration")
    for name,text in files.items():
        path=directory/name
        if not path.exists(): atomic_write(path,text)
        if name=="autostart": path.chmod(0o700)


def enable():
    if os.getuid()==0: raise ValueError("Run as your normal login user, not sudo")
    home=Path.home(); user=account(); block=login_block(user)
    profile=profile_path(home); rc=home/".bashrc"
    for n in PROFILE_NAMES:
        other=home/n
        if other!=profile and other.is_file() and BEGIN in other.read_text():
            raise ValueError(f"Login hook is in inactive profile {other}; disable it before enabling again")
    p_edit=edit_block(profile,block,BEGIN,END,True)
    r_edit=edit_block(rc,GUI_BLOCK,GUI_BEGIN,GUI_END,True)
    configure_session()
    save_edit(rc,*r_edit)
    save_edit(profile,*p_edit)
    print(f"Login chooser enabled for {user} on local tty1. SSH and other VTs remain untouched.")
    missing=gui_ready()
    if missing: print("GUI dependencies missing; terminal remains usable: "+", ".join(missing))


def disable():
    if os.getuid()==0: raise ValueError("Run as your normal login user, not sudo")
    home=Path.home(); block=login_block(account())
    paths=[(home/n,block,BEGIN,END) for n in PROFILE_NAMES]
    paths.append((home/".bashrc",GUI_BLOCK,GUI_BEGIN,GUI_END))
    edits=[]
    for path,content,begin,end in paths:
        # Only inspect files containing our marker; unrelated symlinks are preserved.
        if path.is_file() and begin in path.read_text():
            edits.append((path,edit_block(path,content,begin,end,False)))
    for path,edit in edits: save_edit(path,*edit)
    print("Login hook disabled; local session assets preserved.")


def status():
    home=Path.home(); p=profile_path(home)
    enabled=p.is_file() and login_block(account()) in p.read_text()
    print(f"Login chooser: {'enabled' if enabled else 'disabled'} for {account()} ({p})")
    print(f"Graphical session: {session_dir()}")
    missing=gui_ready()
    print("GUI prerequisites: "+(", ".join(missing) if missing else "available"))
    print("Physical local console:", "yes" if local_vt() else "no")
    if shutil.which("systemctl"):
        try:
            result=subprocess.run(["systemctl","get-default"],capture_output=True,text=True,timeout=3)
            if result.returncode==0:
                target=result.stdout.strip()
                print("System boot target:",target)
                if target=="graphical.target":
                    print("If a display manager starts before the console, select manual console login in DietPi.")
        except (OSError,subprocess.SubprocessError):
            pass


def details():
    try: s=snapshot()
    except (OSError,ValueError): return [f"User: {account()}"]
    m=s["memory"]
    try: disk=shutil.disk_usage("/")
    except OSError: disk=None
    uptime=s["uptime_seconds"]
    up="unknown" if uptime is None else f"{uptime//3600}h {(uptime//60)%60}m"
    temp=s["temperature_c"]
    ram="unknown" if m["percent"] is None else f"{m['percent']}%"
    cpu="CPU temperature unavailable" if temp is None else f"CPU {temp:.1f} C"
    disk_info="Root disk unavailable" if disk is None else f"Root disk {disk.used * 100 // max(1,disk.total)}% used | {disk.free / 2**30:.1f} GiB free"
    return [f"{account()}@{s['host']} | Uptime {up}",f"{cpu} | RAM {ram}",disk_info]


def launch_gui():
    missing=gui_ready()
    if missing: raise ValueError("GUI dependencies missing: "+", ".join(missing)+"; run sd apps to install the desktop")
    directory=session_dir()
    if not all((directory/f).is_file() for f in ("rc.xml","menu.xml","autostart","foot.ini","fuzzel.ini","themerc-override")):
        raise ValueError("GUI session configuration missing; run sd login --select enable --apply")
    runtime=os.environ.get("XDG_RUNTIME_DIR")
    if not runtime or not Path(runtime).is_dir() or Path(runtime).stat().st_uid!=os.getuid():
        raise ValueError("No valid local logind runtime directory; log in directly at the Pi console")
    env=dict(os.environ,SIMPLYDECK_GUI_SESSION="1",XDG_CURRENT_DESKTOP="labwc",
             XDG_SESSION_TYPE="wayland",XDG_SESSION_DESKTOP="labwc",QT_QPA_PLATFORM="wayland")
    argv=["labwc","-C",str(directory)]
    if not env.get("DBUS_SESSION_BUS_ADDRESS"): argv=["dbus-run-session","--",*argv]
    # Do not exec: a successful exit or startup failure returns to the same shell.
    result=subprocess.run(argv,env=env)
    if result.returncode:
        print(f"Wayland exited with status {result.returncode}. Continuing in terminal.",file=sys.stderr)


def choose_session():
    if os.getuid()==0 or not local_vt():
        raise ValueError("Only run the login chooser as a normal user on the physical Pi virtual console; SSH stays terminal-only")
    if os.environ.get("TERM")=="linux":
        sys.stdout.write(linux_console_palette());sys.stdout.flush()
    prefs=load_preferences()
    try:
        selection=choose(LOGIN_MODES,"Welcome",defaults=(prefs.login_default,),multiple=False,
                         exclusive_checkbox=True,details=details() if prefs.login_info else ())
        if selection==["gui"]:
            try: launch_gui()
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                print(f"GUI could not start: {exc}. Continuing in terminal.",file=sys.stderr)
        elif selection==["terminal"] and prefs.login_dashboard:
            from .terminal_dashboard import terminal
            try: terminal()
            except (OSError,ValueError,RuntimeError) as exc:
                print(f"Terminal dashboard unavailable: {exc}",file=sys.stderr)
    except KeyboardInterrupt:
        pass
    print_logo(color="36")
    print(" SIMPLYDECK / TERMINAL")
    if prefs.login_info:
        for row in details(): print(" "+row)
    print("Terminal ready. Type sd for the control center, or sd dashboard for monitoring.")
