import json
import os
from pathlib import Path
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from simplydeck.config import parse, preferences, activate, rollback, load_preferences
from simplydeck.dashboard_model import display_cards
from simplydeck.runtime import Runtime, invoke, choose
from simplydeck.shared_runtime import SharedRuntime
from simplydeck.terminal_dashboard import text_lines
from simplydeck import login

CONFIG = '''version=1
[metrics]
"custom.homelab.cpu"="%"
[login]
terminal_dashboard=true
show_system_info=false
[dashboard]
title="Field Deck"
auto_discover=false
refresh_seconds=1
[[dashboard.cards]]
id="lab"
title="Homelab"
metrics=["custom.homelab.cpu","system.memory"]
[[dashboard.cards]]
id="nav"
title="Navigation"
metrics=["navigation.latitude"]
[[providers]]
id="lab"
kind="simulation"
api_version=1
capabilities=["custom.homelab.cpu"]
[providers.settings.values]
"custom.homelab.cpu"=30
'''

class DashboardTests(unittest.TestCase):
    def test_custom_units_and_layout(self):
        providers,_=parse(CONFIG)
        prefs=preferences(CONFIG)
        r=invoke(providers[1])[0]
        self.assertEqual((r.capability,r.unit,r.value),("custom.homelab.cpu","%",30))
        rows=choose(providers,{"lab":{r.capability:r}},time.time())
        cards=display_cards(rows,prefs)
        self.assertEqual([c[0] for c in cards],["lab","nav"])
        self.assertIn("SIMULATED 30 %",cards[0][2][0])
        self.assertIn("not configured",cards[1][2][0])
        self.assertEqual(text_lines(rows,{},None,prefs)[0][0],"FIELD DECK / LIVE MONITOR")
        self.assertTrue(prefs.login_dashboard)
        self.assertFalse(prefs.login_info)
        for bad in (CONFIG.replace('"custom.homelab.cpu"="%"','"system.memory"="%"',1),
                    CONFIG.replace('id="nav"','id="lab"'),CONFIG.replace('refresh_seconds=1','refresh_seconds=0'),
                    CONFIG.replace('"navigation.latitude"','"missing.metric"'),
                    CONFIG.replace('terminal_dashboard=true','terminal_dashboard=1')):
            with self.assertRaises(ValueError): parse(bad)

    def test_http_numeric_paths_and_redirect(self):
        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path=="/redirect":
                    self.send_response(302);self.send_header("Location","/data");self.end_headers();return
                body=json.dumps({"data":[{"v":"20.5","t":time.time()}]}).encode()
                self.send_response(200);self.send_header("Content-Type","application/json")
                self.end_headers();self.wfile.write(body)
            def log_message(self,*args): pass
        server=ThreadingHTTPServer(("127.0.0.1",0),Handler)
        t=threading.Thread(target=server.serve_forever,daemon=True);t.start()
        cfg=f'''version=1
[metrics]
"custom.lab.load"="%"
[[providers]]
id="http"
kind="http_json"
api_version=1
capabilities=["custom.lab.load"]
[providers.settings]
url="http://127.0.0.1:{server.server_port}/data"
[providers.settings.channels."custom.lab.load"]
path=["data",0,"v"]
timestamp_path=["data",0,"t"]
scale=2
offset=1
'''
        try:
            self.assertEqual(invoke(parse(cfg)[0][1])[0].value,42)
            with self.assertRaises(RuntimeError): invoke(parse(cfg.replace("/data","/redirect"))[0][1])
            with self.assertRaises(ValueError): parse(cfg.replace("127.0.0.1","example.org"))
            with self.assertRaises(ValueError): parse(cfg.replace('url="','bearer_file="/tmp/token"\nurl="'))
        finally:
            server.shutdown();server.server_close();t.join()

    def test_live_config_and_rollback(self):
        with tempfile.TemporaryDirectory() as d:
            state=Path(d);cfg=state/"config.toml"
            activate(cfg,CONFIG)
            runtime=Runtime(cfg,state/"history.sqlite");runtime.start()
            try:
                self.wait(lambda:runtime.dashboard_snapshot()[3].title=="Field Deck")
                cfg.write_text("version=2")
                self.wait(lambda:runtime.snapshot()[2] is not None)
                self.assertEqual(runtime.dashboard_snapshot()[3].title,"Field Deck")
                activate(cfg,CONFIG.replace("Field Deck","Updated Deck"))
                self.wait(lambda:runtime.dashboard_snapshot()[3].title=="Updated Deck")
                # Invalid direct edits preserve the running layout; apply/rollback
                # use the same versioned transaction as providers.
                activate(cfg,CONFIG)
                rollback(cfg)
                self.wait(lambda:runtime.dashboard_snapshot()[3].title=="Updated Deck")
                self.assertEqual(load_preferences(cfg).title,"Updated Deck")
            finally:
                runtime.stop();runtime.thread.join(5)

    def wait(self,predicate,timeout=8):
        end=time.monotonic()+timeout
        while time.monotonic()<end:
            if predicate(): return
            time.sleep(.05)
        self.fail("condition timed out")

    def test_one_shared_collector_and_takeover(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);cfg=root/"config.toml";activate(cfg,CONFIG)
            args=(cfg,root/"history.sqlite",root/"ipc")
            with patch("simplydeck.shared_runtime.Runtime",wraps=Runtime) as factory:
                a,b=SharedRuntime(*args),SharedRuntime(*args)
                try:
                    a.start()
                    self.wait(lambda:"custom.homelab.cpu" in a.snapshot()[0])
                    b.start()
                    self.wait(lambda:"custom.homelab.cpu" in b.snapshot()[0])
                    self.assertEqual(factory.call_count,1)
                    self.assertEqual(a.dashboard_snapshot()[3],b.dashboard_snapshot()[3])
                    a.stop();a.thread.join(5)
                    self.wait(lambda:factory.call_count==2)
                    self.wait(lambda:"custom.homelab.cpu" in b.snapshot()[0])
                finally:
                    a.stop();b.stop()
                    if a.thread.ident: a.thread.join(5)
                    if b.thread.ident: b.thread.join(5)

    def test_login_uses_config_only_after_explicit_choice(self):
        p=preferences(CONFIG)
        with patch.object(login.os,"getuid",return_value=1000),patch.object(login,"local_vt",return_value=True),patch.object(login,"load_preferences",return_value=p),patch.object(login,"choose",return_value=["terminal"]) as choose_menu,patch("simplydeck.terminal_dashboard.terminal") as terminal:
            login.choose_session()
            terminal.assert_called_once()
            self.assertEqual(choose_menu.call_args.kwargs["details"],())
            choose_menu.return_value=None
            login.choose_session()
            terminal.assert_called_once()

if __name__=="__main__": unittest.main()
