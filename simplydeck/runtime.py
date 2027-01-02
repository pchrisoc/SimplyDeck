"""Independent bounded provider processes, priority failover, and history."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
import json
import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
from .config import DEFAULT, config_path, parse, preferences
from .contracts import UNITS, validate_readings

MAX_OUTPUT=65536

def invoke(provider, stop=None):
    argv = provider.settings["argv"] if provider.kind=="command" else [sys.executable,"-P","-m","simplydeck.provider"]
    # No shell, no inherited stdin, bound execution time and kill the process group.
    with tempfile.TemporaryFile() as output:
        env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parent.parent))
        proc=subprocess.Popen(argv,env=env,stdin=subprocess.PIPE,stdout=output,stderr=subprocess.DEVNULL,start_new_session=True)
        try:
            deadline=time.monotonic()+provider.timeout
            payload=json.dumps(asdict(provider)).encode()
            while True:
                if stop is not None and stop.is_set(): raise TimeoutError("shutdown")
                remaining=deadline-time.monotonic()
                if remaining<=0: raise TimeoutError("provider timed out")
                try:
                    proc.communicate(payload,timeout=min(.2,remaining))
                    break
                except subprocess.TimeoutExpired:
                    payload=None
        except (subprocess.TimeoutExpired,TimeoutError):
            try: os.killpg(proc.pid,signal.SIGKILL)
            except ProcessLookupError: pass
            proc.wait()
            raise TimeoutError("provider timed out")
        if proc.returncode:
            raise RuntimeError("provider exited unsuccessfully")
        output.seek(0)
        data=output.read(MAX_OUTPUT+1)
        if len(data)>MAX_OUTPUT:
            raise ValueError("provider output too large")
    return validate_readings(json.loads(data),provider.id,provider.capabilities,units=provider.units or UNITS)

def choose(providers, readings, now, status=None):
    rows={}
    status = status or {}
    for p in sorted(providers,key=lambda p:(-p.priority,p.id)):
        for cap in p.capabilities:
            reading=readings.get(p.id,{}).get(cap)
            condition="missing" if reading is None else ("stale" if now-reading.timestamp>p.stale_after else reading.quality)
            if condition=="healthy" and status.get(p.id)=="degraded": condition="degraded"
            candidate=dict(capability=cap,quality=condition,source=p.id,reading=reading,simulated=p.kind=="simulation")
            rank={"healthy":3,"degraded":2,"stale":1,"missing":0}
            if cap not in rows or rank[condition]>rank[rows[cap]["quality"]]:
                rows[cap]=candidate
    return rows

class History:
    def __init__(self,path):
        path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.db=sqlite3.connect(path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS readings (source TEXT, capability TEXT, timestamp REAL, value REAL, unit TEXT, quality TEXT, simulated INTEGER, PRIMARY KEY(source,capability,timestamp))")
    def save(self,readings,simulated=False):
        with self.db:
            self.db.executemany("INSERT OR IGNORE INTO readings VALUES (?,?,?,?,?,?,?)",[(r.source,r.capability,r.timestamp,r.value,r.unit,r.quality,int(simulated)) for r in readings])
    def prune(self,days):
        with self.db:
            self.db.execute("DELETE FROM readings WHERE timestamp < ?",(time.time()-days*86400,))
    def close(self): self.db.close()

class Runtime:
    def __init__(self,path=None,history=None):
        self.path=Path(path or config_path())
        state=Path(os.environ.get("XDG_STATE_HOME",Path.home()/".local/state"))
        self.history=Path(history or state/"simplydeck/history.sqlite")
        self.lock=threading.Lock()
        self.rows={}; self.status={}; self.error=None; self.prefs=preferences(DEFAULT)
        self.stop_event=threading.Event()
        self.thread=threading.Thread(target=self._run,daemon=True)
    def start(self): self.thread.start()
    def stop(self): self.stop_event.set()
    def snapshot(self):
        with self.lock: return dict(self.rows),dict(self.status),self.error
    def dashboard_snapshot(self):
        with self.lock: return dict(self.rows),dict(self.status),self.error,self.prefs
    def _run(self):
        providers,retention=parse(DEFAULT)
        prefs=preferences(DEFAULT)
        current=None; config_error=None; history_error=None
        cache={}; pending={}; next_run={}; failures={}; status={}
        last_prune=0
        history=None
        pool=ThreadPoolExecutor(max_workers=33)
        try:
            while not self.stop_event.is_set():
                try:
                    text=self.path.read_text() if self.path.exists() else DEFAULT
                    if current!=text:
                        new,retention=parse(text)
                        changed={p.id for p in providers if p not in new}
                        for pid in changed:
                            cache.pop(pid,None); next_run.pop(pid,None); failures.pop(pid,None); status.pop(pid,None)
                        providers=new; prefs=preferences(text); current=text
                    config_error=None
                except (OSError,ValueError,TypeError) as e:
                    config_error="Config rejected; retaining last valid settings: "+str(e)
                    if current is None:
                        try:
                            text=self.path.with_suffix(".previous.toml").read_text()
                            providers,retention=parse(text); prefs=preferences(text); current=text
                        except (OSError,ValueError,TypeError): pass
                now=time.monotonic()
                active={p.id:p for p in providers}
                for pid,(p,future) in list(pending.items()):
                    if not future.done(): continue
                    del pending[pid]
                    if active.get(pid)!=p: continue
                    try:
                        samples=future.result()
                        cache[pid]={r.capability:r for r in samples}
                        failures[pid]=0; status[pid]="healthy" if samples else "missing"
                        next_run[pid]=now+p.interval
                        try:
                            if history is None: history=History(self.history)
                            history.save(samples,p.kind=="simulation")
                            history_error=None
                        except (OSError,sqlite3.Error) as e:
                            history_error="History unavailable: "+str(e)
                    except Exception as e:
                        failures[pid]=failures.get(pid,0)+1
                        status[pid]="missing" if not cache.get(pid) else "degraded"
                        next_run[pid]=now+min(60,p.interval*2**min(failures[pid],10))
                for p in providers:
                    if p.id not in pending and now>=next_run.get(p.id,0):
                        pending[p.id]=(p,pool.submit(invoke,p,self.stop_event))
                if history and now-last_prune>=3600:
                    try:
                        history.prune(retention); last_prune=now
                    except sqlite3.Error as e:
                        history_error="History prune failed: "+str(e); last_prune=now
                rows=choose(providers,cache,time.time(),status)
                with self.lock:
                    self.rows=rows; self.status=dict(status); self.error=config_error or history_error; self.prefs=prefs
                self.stop_event.wait(.2)
        finally:
            pool.shutdown(wait=True,cancel_futures=True)
            if history: history.close()


def main():
    """Run the same collection engine headlessly; periodic local JSON status."""
    import argparse
    ap=argparse.ArgumentParser()
    ap.add_argument("--once",action="store_true")
    args=ap.parse_args()
    from .shared_runtime import SharedRuntime
    runtime=SharedRuntime()
    runtime.start()
    def stop_handler(*_):
        runtime.stop()
    signal.signal(signal.SIGTERM,stop_handler)
    signal.signal(signal.SIGINT,stop_handler)
    try:
        while not runtime.stop_event.wait(2):
            rows,status,error=runtime.snapshot()
            print(json.dumps({"capabilities":{cap:dict(row,reading=asdict(row["reading"]) if row["reading"] else None) for cap,row in rows.items()},"providers":status,"error":error}),flush=True)
            if args.once: break
    finally:
        runtime.stop()
        runtime.thread.join()

if __name__=="__main__":
    main()
