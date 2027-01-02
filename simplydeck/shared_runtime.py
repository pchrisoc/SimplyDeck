"""One collector per user/configuration; dashboards and headless service share snapshots.

Lock and snapshots are private local IPC, not a remote API. A follower takes
ownership if the leader exits. No separate service is required.
"""
from dataclasses import asdict
import fcntl
import hashlib
import json
import os
from pathlib import Path
import stat
import tempfile
import threading
import time
from .config import config_path
from .contracts import Reading
from .dashboard_model import Preferences, preferences_from_dict
from .runtime import Runtime

def private_directory(path):
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    st = path.lstat()
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
        raise ValueError(f"Unsafe collector directory: {path}")
    return path

def ipc_directory(config):
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime:
        root = Path(runtime)
        try:
            st = root.lstat()
            if not stat.S_ISDIR(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise ValueError("invalid runtime directory")
            base = root / "simplydeck-collector"
        except (OSError,ValueError):
            base = Path(tempfile.gettempdir()) / f"simplydeck-collector-{os.getuid()}"
    else:
        base = Path(tempfile.gettempdir()) / f"simplydeck-collector-{os.getuid()}"
    key = hashlib.sha256(os.fsencode(config.resolve())).hexdigest()[:20]
    return private_directory(private_directory(base) / key)

def encode(snapshot):
    rows,status,error,prefs = snapshot
    return json.dumps({"rows": {cap: dict(row,reading=asdict(row["reading"]) if row["reading"] else None) for cap,row in rows.items()},
                       "status": status, "error": error, "preferences": asdict(prefs), "written": time.monotonic()}, allow_nan=False)

def decode(text):
    data = json.loads(text)
    if not 0 <= time.monotonic()-data["written"] <= 6:
        raise ValueError("collector snapshot expired")
    rows = {cap:dict(row,reading=Reading(**row["reading"]) if row["reading"] else None) for cap,row in data["rows"].items()}
    return rows,data["status"],data["error"],preferences_from_dict(data["preferences"])

class SharedRuntime:
    def __init__(self, path=None, history=None, directory=None):
        self.path = Path(path or config_path())
        self.history = history
        self.directory = private_directory(Path(directory)) if directory else ipc_directory(self.path)
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._run, daemon=True)
        self._lock = threading.Lock()
        self._snapshot = ({}, {}, "Waiting for collector", Preferences())
    def start(self): self.thread.start()
    def stop(self): self.stop_event.set()
    def dashboard_snapshot(self):
        with self._lock: return self._snapshot
    def snapshot(self):
        return self.dashboard_snapshot()[:3]
    def _set(self, snapshot):
        with self._lock: self._snapshot = snapshot
    def _run(self):
        fd = None
        collector = None
        lock_path = self.directory / "collector.lock"
        snapshot_path = self.directory / "snapshot.json"
        try:
            fd = os.open(lock_path, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
            st = os.fstat(fd)
            if not stat.S_ISREG(st.st_mode) or st.st_uid != os.getuid() or st.st_mode & 0o077:
                raise ValueError("Unsafe collector lock")
            while not self.stop_event.is_set():
                try:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    try:
                        with snapshot_path.open() as stream:
                            raw = stream.read(1024*1024+1)
                        if len(raw) > 1024*1024: raise ValueError("oversize collector snapshot")
                        self._set(decode(raw))
                    except (OSError,ValueError,KeyError,TypeError):
                        self._set(({}, {}, "Waiting for shared collector", self.dashboard_snapshot()[3]))
                    self.stop_event.wait(.5)
                    continue
                # Only the lock owner starts providers. Retain lock until all
                # active provider subprocesses have stopped.
                snapshot_path.unlink(missing_ok=True)
                collector = Runtime(self.path, self.history)
                collector.start()
                while not self.stop_event.is_set():
                    if not collector.thread.is_alive():
                        raise RuntimeError("Collection engine stopped")
                    snapshot = collector.dashboard_snapshot()
                    self._set(snapshot)
                    temp_fd, temp = tempfile.mkstemp(dir=self.directory)
                    try:
                        with os.fdopen(temp_fd,"w") as f: f.write(encode(snapshot))
                        os.replace(temp,snapshot_path)
                    finally:
                        if os.path.exists(temp): os.unlink(temp)
                    self.stop_event.wait(1)
                break
        except (OSError,ValueError,RuntimeError) as exc:
            self._set(({}, {}, "Collector unavailable: "+str(exc), self.dashboard_snapshot()[3]))
        finally:
            if collector:
                collector.stop()
                collector.thread.join()
                snapshot_path.unlink(missing_ok=True)
            if fd is not None: os.close(fd)
