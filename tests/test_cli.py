"""CLI contract tests; never touch live hardware, accounts or networking."""
import io
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from simplydeck import cli, toolops as o


class CLI(unittest.TestCase):
    def test_all_commands_and_actions(self):
        self.assertEqual(set(cli.COMMANDS), set(
            "doctor update backup power login dashboard desktop clean status wifi network vpn hotspot ssh bluetooth hardware gps mesh sensors arduino maps weather radio notes files sync security apps display theme".split()))
        for name,(_,actions) in cli.COMMANDS.items():
            self.assertTrue(actions)
            with self.subTest(name=name), patch("sys.stdout",new=io.StringIO()):
                self.assertEqual(cli.main([name,"--list"]),0)
                self.assertEqual(cli.run_command(name,list(actions),dry=True),0)

    def test_mutation_requires_apply(self):
        action=cli.Action("test", lambda _: self.fail("mutation executed"), True)
        with patch.dict(cli.COMMANDS,{"test":("test",{"write":action})}):
            self.assertEqual(cli.run_command("test",["write"]),0)
            self.assertEqual(cli.run_command("test",["write"],dry=True),0)

    def test_apply_and_deduplication(self):
        called=[]
        a=cli.Action("test",lambda v:called.append(v),True,"value")
        with patch.dict(cli.COMMANDS,{"test":("test",{"write":a})}),patch("os.geteuid",return_value=1000):
            self.assertEqual(cli.run_command("test",["write","write"],apply=True,value="abc"),0)
            self.assertEqual(called,["abc"])

    def test_no_root_mutation(self):
        a=cli.Action("test",lambda _:self.fail("root mutation"),True)
        with patch.dict(cli.COMMANDS,{"test":("test",{"write":a})}),patch("os.geteuid",return_value=0):
            self.assertEqual(cli.run_command("test",["write"],apply=True),1)

    def test_interactive_cancel(self):
        a=cli.Action("test",lambda _:self.fail("cancelled mutation"),True)
        with patch.dict(cli.COMMANDS,{"test":("test",{"write":a})}),patch("os.geteuid",return_value=1000),patch.object(cli,"choose",return_value=["no"]):
            self.assertEqual(cli.run_command("test",["write"],interactive=True),0)

    def test_parameter_validation(self):
        with self.assertRaises(ValueError): cli.run_command("wifi",["connect"],apply=True)
        with self.assertRaises(ValueError): cli.run_command("wifi",["missing"])
        with self.assertRaises(ValueError): o.iface("../bad")
        with self.assertRaises(ValueError): o.ssh_connect("-oProxyCommand=bad")
        with self.assertRaises(ValueError): o.map_import("/nonexistent")
        with self.assertRaises(ValueError): o.brightness("0")

    def test_gps_track_private(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ,{"XDG_DATA_HOME":td}):
            with patch.object(o,"gps_points",return_value=iter([{"lat":1,"lon":2,"time":"2027-01-01T00:00:00Z"}])):
                o.gps_record("1")
            p=next((Path(td)/"simplydeck/tracks").glob("*.gpx"))
            self.assertIn('lat="1" lon="2"',p.read_text())
            self.assertEqual(p.stat().st_mode & 0o777,0o600)

    def test_import_no_overwrite(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ,{"XDG_DATA_HOME":td}):
            p=Path(td)/"test.gpx"; p.write_text("a")
            o.map_import(str(p)); p.write_text("b")
            with self.assertRaises(ValueError): o.map_import(str(p))
            self.assertEqual((Path(td)/"simplydeck/maps/test.gpx").read_text(),"a")

    def test_theme_preserves_bashrc(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ,{"HOME":td,"XDG_STATE_HOME":td}):
            p=Path(td)/".bashrc"; p.write_text("# original\n")
            o.shell_theme(True); block=p.read_text()
            o.shell_theme(True); self.assertEqual(p.read_text(),block)
            o.shell_theme(False); self.assertEqual(p.read_text(),"# original\n")
            self.assertTrue(list((Path(td)/"simplydeck").glob("bashrc-*")))

    def test_sync_preview_and_no_delete(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{"XDG_DATA_HOME":td}):
            (Path(td)/"simplydeck/notes").mkdir(parents=True)
            with patch.object(o,"execute") as run:
                o.sync("host:/data",False)
                args=run.call_args.args[0]
                self.assertIn("--dry-run",args); self.assertIn("--ignore-existing",args)
                self.assertNotIn("--delete",args)
            with self.assertRaises(ValueError): o.sync("host:/path;bad",True)

    def test_shell_and_cli_alias(self):
        root=Path(__file__).resolve().parents[1]
        subprocess.run(["bash","-n",str(root/"install/simplydeck")],check=True)
        result=subprocess.run(["bash","-n",str(root/"install/install.sh")],check=True)
        code=(root/"install/install.sh").read_text()
        self.assertIn("ln -s simplydeck",code)
        self.assertIn("Existing unrelated",code)


if __name__=="__main__": unittest.main()
