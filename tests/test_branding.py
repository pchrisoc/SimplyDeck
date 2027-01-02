"""Branding checks without a real display or hardware."""
import io
import unittest
from unittest.mock import patch
from simplydeck.branding import LOGO_LINES, LOGO_WIDTH, menu_logo, print_logo

class Branding(unittest.TestCase):
    def test_full_art_matches_simplyhost_header(self):
        self.assertEqual(len(LOGO_LINES),12)
        self.assertEqual(LOGO_LINES[0], "   _____ _                 _")
        self.assertEqual(LOGO_LINES[-1], "   |_|  |_|\\___/|___/\\__|")
        self.assertEqual(menu_logo(24,80),LOGO_LINES)

    def test_compact_small_display(self):
        self.assertEqual(menu_logo(14,80),(" SIMPLYHOST",))
        self.assertEqual(menu_logo(24,LOGO_WIDTH),(" SIMPLYHOST",))
        self.assertEqual(menu_logo(6,80),())

    def test_noninteractive_output_unchanged(self):
        s=io.StringIO()
        print_logo(s)
        self.assertEqual(s.getvalue(),"")

    def test_tty_output(self):
        class Terminal(io.StringIO):
            def isatty(self): return True
        t=Terminal()
        with patch("simplydeck.branding.shutil.get_terminal_size",return_value=__import__("os").terminal_size((80,24))):
            print_logo(t)
        self.assertEqual(t.getvalue().splitlines(),list(LOGO_LINES))
