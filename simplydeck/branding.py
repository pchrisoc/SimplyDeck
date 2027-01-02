"""Shared SimplyDeck ASCII branding, using the supplied artwork."""
import shutil
import sys

LOGO_LINES = (
    "   _____ _                 _",
    "  / ____(_)               | |",
    " | (___  _ _ __ ___  _ __ | |_   _",
    "  \\___ \\| | '_ ` _ \\| '_ \\| | | | |",
    "  ____) | | | | | | | |_) | | |_| |",
    " |_____/|_|_| |_| |_| .__/|_|\\__, |",
    "    _____           | |       __/ |",
    "   |  __ \\          | |      |___/",
    "   | |  | | ___  ___| | __",
    "   | |  | |/ _ \\/ __| |/ /",
    "   | |__| |  __/ (__|   <",
    "   |_____/ \\___|\\___|_|\\_\\",
)
LOGO_WIDTH = max(map(len, LOGO_LINES))


def menu_logo(height, width):
    """Keep enough rows for selectable options even on small field displays."""
    if height >= len(LOGO_LINES) + 9 and width > LOGO_WIDTH:
        return LOGO_LINES
    if height >= 8 and width >= 13:
        return (" SIMPLYDECK",)
    return ()


def print_logo(stream=None, *, color=None):
    """Terminal-only header; do not pollute piped/machine-readable output."""
    stream = sys.stdout if stream is None else stream
    if not stream.isatty():
        return
    width = shutil.get_terminal_size((80, 24)).columns
    lines = LOGO_LINES if width >= LOGO_WIDTH else (" SIMPLYDECK",)
    for line in lines:
        print(f"\033[1;{color}m{line}\033[0m" if color else line, file=stream)
