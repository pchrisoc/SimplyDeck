"""Offline installer tests, no sudo, apt, downloads or hardware access."""
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import tomllib
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]/"install"
sys.path.insert(0,str(HERE))
import setup
from catalog import MODULES, PRESETS, packages, resolve

class Installer(unittest.TestCase):
    def test_dependencies_and_presets(self):
        self.assertEqual(resolve(["autostart"]), ["base","wayland","desktop","autostart"])
        self.assertEqual(resolve(["meshtastic"]), ["base","radio","meshtastic"])
        for preset in PRESETS.values():
            self.assertNotIn("security",preset)
            self.assertNotIn("autostart",preset)
        self.assertFalse(any("chromium" in p or "webengine" in p for p in packages(MODULES)))
        with self.assertRaises(ValueError): resolve(["unknown"])

    def test_additive_remove_and_dependency_guard(self):
        current = resolve(["desktop","fonts","security"])
        self.assertIn("security",setup.select(current,"minimal"))
        self.assertNotIn("fonts",setup.select(current,modules=["fonts"],action="remove"))
        with self.assertRaises(ValueError): setup.select(current,modules=["wayland"],action="remove")
        with self.assertRaises(ValueError): setup.select(current,modules=["base"],action="remove")

    def test_menu_choice_validation(self):
        with patch.object(setup,"choose",side_effect=[["custom"],["wayland","desktop"]]):
            self.assertEqual(setup.menu(None,[])[2],["wayland","desktop"])
        with patch.object(setup,"choose",return_value=["config-rollback"]):
            self.assertEqual(setup.menu(None,[])[0],"config-rollback")
        with patch.object(setup,"choose",return_value=None):
            self.assertEqual(setup.menu(None,[])[0],"exit")
        with patch.object(setup,"choose",return_value=None):
            self.assertIsNone(setup.choices(None,[]))

    def test_autostart_preserves_unrelated_text_and_handles_edits(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"autostart"
            path.write_text("existing &\n")
            setup.reconcile_autostart(path,True)
            setup.reconcile_autostart(path,True)
            self.assertEqual(path.read_text().count(setup.BEGIN),1)
            setup.reconcile_autostart(path,False)
            self.assertEqual(path.read_text(),"existing &\n")
            path.write_text(setup.BEGIN+"\nedited\n"+setup.END+"\n")
            with self.assertRaises(ValueError): setup.reconcile_autostart(path,False)
            self.assertIn("edited",path.read_text())

    def test_existing_user_config_and_exact_removal(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/"config"
            path.write_text("custom")
            setup.ensure_new(path,"default")
            setup.remove_exact(path,"default")
            self.assertEqual(path.read_text(),"custom")
            setup.remove_exact(path,"custom")
            self.assertFalse(path.exists())

    def test_backup_consistent_sqlite_and_private_permissions(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            with patch.dict(os.environ,{"XDG_CONFIG_HOME":str(root/"cfg"),"XDG_STATE_HOME":str(root/"state")}):
                cfg=root/"cfg/simplydeck/config.toml"
                cfg.parent.mkdir(parents=True); cfg.write_text("version = 1\n")
                db=root/"state/simplydeck/history.sqlite"
                db.parent.mkdir(parents=True)
                with sqlite3.connect(db) as con:
                    con.execute("pragma journal_mode=WAL")
                    con.execute("create table readings(x)"); con.execute("insert into readings values (42)"); con.commit()
                    backup=setup.backup()
                    with sqlite3.connect(backup/"history.sqlite") as copy:
                        self.assertEqual(copy.execute("select x from readings").fetchone(),(42,))
                self.assertEqual((backup/"simplydeck/config.toml").read_text(),"version = 1\n")
                self.assertEqual(backup.stat().st_mode & 0o777,0o700)

    def test_failed_user_module_is_recorded_and_other_modules_continue(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            env={"XDG_CONFIG_HOME":str(root/"cfg"),"XDG_DATA_HOME":str(root/"data"),"XDG_STATE_HOME":str(root/"state")}
            with patch.dict(os.environ,env), patch.object(setup,"font_install",side_effect=ValueError("bad hash")), patch.object(setup,"nvim_install") as nvim:
                with self.assertRaises(RuntimeError): setup.user_setup(resolve(["desktop","fonts","neovim"]),"install")
                nvim.assert_called_once()
                config=root/"cfg/simplydeck/config.toml"
                self.assertEqual(config.read_text(),"version = 1\n")
                state=tomllib.loads((config.parent/"installation.toml").read_text())
                self.assertEqual(state["failed"],["fonts"])
                self.assertIn("monospace",(root/"cfg/foot/foot.ini").read_text())

    def test_dry_run_does_not_modify_user_state(self):
        if os.geteuid()==0: self.skipTest("normal user required")
        with tempfile.TemporaryDirectory() as td:
            env=dict(os.environ, XDG_CONFIG_HOME=td+"/cfg", XDG_STATE_HOME=td+"/state")
            with patch.dict(os.environ,env), patch.object(setup,"installed",return_value=[]), patch.object(setup,"tty",return_value=None), patch.object(setup,"run") as run:
                self.assertEqual(setup.main(["--profile","simplydeck","--dry-run"]),0)
                args=run.call_args.args[0]
                self.assertIn("--dry-run",args)
                self.assertNotIn("--profile=security",args)
            self.assertFalse((Path(td)/"cfg").exists())
            self.assertFalse((Path(td)/"state").exists())

    def test_shell_syntax(self):
        for path in [HERE/"install.sh", HERE/"simplydeck.sh", *HERE.glob("simplydeck-*")]:
            subprocess.run(["bash","-n",str(path)],check=True)

    def test_meshtastic_removal_preserves_external_link(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); venv=root/"venvs"; venv.mkdir()
            exe=venv/"some/bin/meshtastic"; exe.parent.mkdir(parents=True); exe.touch()
            link=root/"command"; link.symlink_to(exe)
            with patch.object(setup,"mesh_paths",return_value=(venv,link)):
                setup.mesh_remove()
                self.assertFalse(link.is_symlink()); self.assertTrue(exe.exists())
                external=root/"outside"; external.touch(); link.symlink_to(external)
                setup.mesh_remove(); self.assertTrue(link.is_symlink())

if __name__ == "__main__": unittest.main()
