"""Console chooser and managed login profile tests; no real local login or GUI."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

from simplydeck import login
from simplydeck.appearance import SOLARIZED, NAVY, foot_ini, linux_console_palette


class LoginTests(unittest.TestCase):
    def test_palette_matches_simplyhost(self):
        self.assertEqual(SOLARIZED[4],"268BD2")
        self.assertEqual(NAVY["bg"],"#102A43")
        text=foot_ini("JetBrainsMono Nerd Font Mono")
        self.assertIn("background=002b36",text)
        self.assertIn("foreground=a3b6b8",text)
        self.assertIn("regular4=268bd2",text)
        self.assertEqual(linux_console_palette().count("\033]P"),16)

    def test_managed_profile_enable_disable(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td)
            p=home/".profile"; p.write_text("# my existing profile\n"); p.chmod(0o640)
            rc=home/".bashrc"; rc.write_text("# my bash config\n")
            env={"HOME":td,"XDG_CONFIG_HOME":td+"/config","XDG_STATE_HOME":td+"/state"}
            with patch.dict(os.environ,env),patch.object(login,"account",return_value="pchrisoc"),patch.object(login.os,"getuid",return_value=1000),patch.object(login,"gui_ready",return_value=[]):
                login.enable()
                previous=p.read_text(); self.assertIn(login.login_block("pchrisoc"),previous)
                self.assertIn(login.GUI_BLOCK,rc.read_text())
                self.assertEqual(p.stat().st_mode & 0o777,0o640)
                login.enable(); self.assertEqual(previous,p.read_text())
                for f in ("rc.xml","menu.xml"):
                    ET.parse(login.session_dir()/f)
                self.assertIn("simplydeck-launch &",(login.session_dir()/"autostart").read_text())
                self.assertIn("background=002b36",(login.session_dir()/"foot.ini").read_text())
                self.assertIn("background=0b2135ff",(login.session_dir()/"fuzzel.ini").read_text())
                self.assertTrue(list(login.state_dir().glob("login-*")))
                login.disable()
                self.assertEqual(p.read_text(),"# my existing profile\n")
                self.assertEqual(rc.read_text(),"# my bash config\n")
                self.assertTrue((login.session_dir()/"rc.xml").is_file())

    def test_active_profile_and_edited_block(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td); (home/".profile").touch(); p=home/".bash_profile"; p.touch()
            self.assertEqual(login.profile_path(home),p)
            p.write_text(login.BEGIN+"\ncustom modification\n"+login.END+"\n")
            with self.assertRaises(ValueError):
                login.edit_block(p,login.login_block("pchrisoc"),login.BEGIN,login.END,False)

    def test_shell_hook_guards(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); f=root/"hook"; f.write_text(login.login_block("pchrisoc"))
            subprocess.run(["bash","-n",f],check=True)
            for name,text in {"id":"echo pchrisoc","tty":"echo /dev/tty1","simplydeck":"echo LOGIN_CHOOSER"}.items():
                p=root/name; p.write_text("#!/bin/sh\n"+text+"\n");p.chmod(0o700)
            env=dict(os.environ,PATH=td+":"+os.environ["PATH"])
            for key in ("SSH_CONNECTION","SSH_TTY","SSH_CLIENT","DISPLAY","WAYLAND_DISPLAY","SIMPLYDECK_LOGIN_SHOWN"):
                env.pop(key,None)
            cmd=["bash","--noprofile","--norc","-ic",f"source {f}; source {f}"]
            result=subprocess.run(cmd,env=env,capture_output=True,text=True,check=True)
            self.assertEqual(result.stdout.count("LOGIN_CHOOSER"),1)
            for key in ("SSH_CONNECTION","SSH_TTY","SSH_CLIENT","DISPLAY","WAYLAND_DISPLAY"):
                result=subprocess.run(cmd,env=dict(env,**{key:"active value"}),capture_output=True,text=True,check=True)
                self.assertNotIn("LOGIN_CHOOSER",result.stdout)
            tty=root/"tty"; tty.write_text("#!/bin/sh\necho /dev/tty2\n")
            result=subprocess.run(cmd,env=env,capture_output=True,text=True,check=True)
            self.assertNotIn("LOGIN_CHOOSER",result.stdout)

    def test_terminal_and_cancel_never_start_gui(self):
        with patch.object(login.os,"getuid",return_value=1000),patch.object(login,"local_vt",return_value=True),patch.object(login,"details",return_value=[]),patch.object(login,"launch_gui") as launch:
            for choice in (["terminal"],None,[]):
                with patch.object(login,"choose",return_value=choice): login.choose_session()
            launch.assert_not_called()
            with patch.object(login,"choose",return_value=["gui"]): login.choose_session()
            launch.assert_called_once()

    def test_gui_failure_returns_to_shell(self):
        with patch.object(login.os,"getuid",return_value=1000),patch.object(login,"local_vt",return_value=True),patch.object(login,"details",return_value=[]),patch.object(login,"choose",return_value=["gui"]),patch.object(login,"launch_gui",side_effect=ValueError("unavailable")):
            login.choose_session()

    def test_remote_rejected(self):
        with patch.object(login.os,"getuid",return_value=1000),patch.object(login,"local_vt",return_value=False),patch.object(login,"choose") as select:
            with self.assertRaises(ValueError): login.choose_session()
            select.assert_not_called()

    def test_theme_config_customization_preserved(self):
        with tempfile.TemporaryDirectory() as td,patch.dict(os.environ,{"XDG_CONFIG_HOME":td}):
            login.configure_session()
            p=login.session_dir()/"foot.ini";p.write_text("custom")
            with self.assertRaises(ValueError): login.configure_session()
            self.assertEqual(p.read_text(),"custom")

if __name__=="__main__": unittest.main()
