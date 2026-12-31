import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from simplydeck.config import parse,activate,rollback
from simplydeck.contracts import validate_readings
from simplydeck.runtime import Runtime,choose,invoke,History

def provider(pid,priority=0,kind="simulation",settings=None):
    if settings is None: settings='[providers.settings.values]\n"environment.temperature"=295.0'
    return f'''\n[[providers]]
id="{pid}"
kind="{kind}"
api_version=1
capabilities=["environment.temperature"]
priority={priority}
interval=0.2
timeout=0.6
stale_after=1
{settings}
'''
def reading(value=295,stamp=None):
    return dict(capability="environment.temperature",value=value,unit="K",timestamp=time.time() if stamp is None else stamp)

class Modularity(unittest.TestCase):
    def test_base(self):
        p,_=parse("version=1")
        self.assertEqual(len(p),1)
        self.assertTrue(invoke(p[0]))
    def test_invalid_config(self):
        for x in ("version=2","version=1\nunknown=1","version=1"+provider("p").replace("api_version=1","api_version=2")):
            with self.assertRaises(ValueError): parse(x)
    def test_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"config.toml"
            activate(p,"version=1"+provider("a"))
            activate(p,"version=1"+provider("b"))
            with self.assertRaises(ValueError): activate(p,"version=2")
            rollback(p)
            self.assertIn('id="a"',p.read_text())
    def test_validation_and_failover(self):
        ps,_=parse("version=1"+provider("a",10)+provider("b",1))
        cap="environment.temperature"
        r=lambda p,t: validate_readings([reading(stamp=t)],p,[cap])[0]
        now=time.time()
        cache={"a":{cap:r("a",now)},"b":{cap:r("b",now)}}
        self.assertEqual(choose(ps,cache,now)[cap]["source"],"a")
        self.assertEqual(choose(ps,cache,now,{"a":"degraded"})[cap]["source"],"b")
        self.assertEqual(choose(ps,cache,now+2)[cap]["quality"],"stale")
        self.assertEqual(choose(ps,{},now)[cap]["quality"],"missing")
        for bad in [reading(float("nan")),reading(stamp=now+100),dict(reading(),unit="C")]:
            with self.assertRaises(ValueError): validate_readings([bad],"a",[cap])
    def test_sysfs_explicit_and_discovery(self):
        from simplydeck.discovery import serial_devices
        cfg=provider("hwmon",kind="sysfs",settings='[providers.settings.channels."environment.temperature"]\npath="/sys/class/hwmon/hwmon0/temp1_input"\nscale=0.001\noffset=273.15')
        parse("version=1"+cfg)
        with self.assertRaises(ValueError):
            parse("version=1"+cfg.replace("/sys/class/hwmon/hwmon0/temp1_input","/etc/passwd"))
        with self.assertRaises(ValueError):
            parse("version=1"+provider("s",kind="serial_json",settings='[providers.settings]\ndevice="/dev/ttyUSB0"\nbaud=115200'))
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(serial_devices(Path(d)),[])
    def test_timeout(self):
        args=json.dumps([sys.executable,"-c","import time;time.sleep(10)"])
        p,_=parse("version=1"+provider("slow",kind="command",settings="[providers.settings]\nargv="+args))
        with self.assertRaises(TimeoutError): invoke(p[1])
    def test_hotplug_reload_history(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"config.toml"; data=Path(d)/"sensor.json"; db=Path(d)/"history.sqlite"
            cap="environment.temperature"
            activate(path,"version=1"+provider("sensor",kind="json_file",settings="[providers.settings]\npath="+json.dumps(str(data))))
            runtime=Runtime(path,db); runtime.start()
            def wait(pred):
                end=time.monotonic()+8
                while time.monotonic()<end:
                    if pred(): return
                    time.sleep(.05)
                self.fail("condition timed out: "+str(runtime.snapshot()))
            try:
                wait(lambda: runtime.snapshot()[1].get("sensor")=="missing")
                data.write_text(json.dumps([reading()]))
                wait(lambda: runtime.snapshot()[0].get(cap,{}).get("quality")=="healthy")
                data.unlink()
                wait(lambda: runtime.snapshot()[0].get(cap,{}).get("quality") in ("degraded","stale"))
                data.write_text(json.dumps([reading()]))
                wait(lambda: runtime.snapshot()[1].get("sensor")=="healthy")
                activate(path,"version=1"+provider("replacement"))
                wait(lambda: runtime.snapshot()[0].get(cap,{}).get("source")=="replacement")
                wait(lambda: runtime.snapshot()[0].get(cap,{}).get("simulated") is True)
                path.write_text("version=2")
                wait(lambda: runtime.snapshot()[2] is not None)
                self.assertEqual(runtime.snapshot()[0][cap]["source"],"replacement")
                activate(path,"version=1")
                wait(lambda: cap not in runtime.snapshot()[0])
                import sqlite3
                with sqlite3.connect(db) as conn:
                    self.assertGreater(conn.execute("SELECT count(*) FROM readings WHERE source='sensor'").fetchone()[0],0)
            finally:
                runtime.stop(); runtime.thread.join(3)

if __name__=="__main__": unittest.main()
