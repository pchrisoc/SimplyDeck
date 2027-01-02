"""Low-power foreground terminal dashboard, sharing the native Qt model."""
import curses
import os
import sys
import time
from .branding import LOGO_LINES
from .dashboard_model import display_cards
from .shared_runtime import SharedRuntime

def text_lines(rows, status, error, prefs):
    lines = [(prefs.title.upper()+" / LIVE MONITOR", "heading"),
             (error or f"{sum(v == 'healthy' for v in status.values())}/{len(status)} providers healthy", "notice")]
    for _, title, metrics in display_cards(rows,prefs):
        lines.append(("", "normal"))
        lines.append((title.upper(),"heading"))
        lines.extend((line,"normal") for line in metrics)
    if len(lines) == 2:
        lines.append(("Waiting for configured readings…","notice"))
    return lines

def _screen(screen, runtime):
    try: curses.curs_set(0)
    except curses.error: pass
    screen.keypad(True)
    normal, heading, notice = 0, curses.A_BOLD, curses.A_BOLD
    try:
        if curses.has_colors():
            curses.use_default_colors()
            curses.init_pair(1,curses.COLOR_CYAN,-1)
            curses.init_pair(2,curses.COLOR_YELLOW,-1)
            heading |= curses.color_pair(1)
            notice |= curses.color_pair(2)
    except curses.error: pass
    styles = {"normal":normal,"heading":heading,"notice":notice}
    offset = 0
    while True:
        rows,status,error,prefs = runtime.dashboard_snapshot()
        h,w = screen.getmaxyx()
        lines = text_lines(rows,status,error,prefs)
        # On small field displays prioritize metrics over decorative logo.
        if h >= 28 and w > max(map(len,LOGO_LINES)):
            lines = [(line,"heading") for line in LOGO_LINES]+lines
        height = max(1,h-1)
        offset = min(offset,max(0,len(lines)-height))
        screen.erase()
        def put(y,line,style):
            if 0 <= y < h and w > 1:
                try: screen.addnstr(y,0,line,w-1,style)
                except curses.error: pass
        for y,(line,style) in enumerate(lines[offset:offset+height]):
            put(y,line,styles[style])
        put(h-1,"↑↓ Scroll | PgUp/PgDn | Esc/q Exit",heading)
        screen.refresh()
        screen.timeout(round(prefs.refresh_seconds*1000))
        key=screen.getch()
        if key in (27,ord("q"),ord("Q")): return
        if key in (curses.KEY_DOWN,ord("j")): offset+=1
        if key in (curses.KEY_UP,ord("k")): offset=max(0,offset-1)
        if key==curses.KEY_NPAGE: offset+=height
        if key==curses.KEY_PPAGE: offset=max(0,offset-height)
        if key==curses.KEY_HOME: offset=0
        if key==curses.KEY_END: offset=len(lines)

def terminal():
    if not sys.stdin.isatty() or not sys.stdout.isatty() or os.environ.get("TERM") in (None,"","dumb"):
        raise ValueError("Dashboard requires an interactive terminal; use the snapshot action instead")
    runtime=SharedRuntime()
    runtime.start()
    try:
        curses.wrapper(_screen,runtime)
    finally:
        runtime.stop()
        runtime.thread.join(5)

def snapshot():
    runtime=SharedRuntime()
    runtime.start()
    try:
        # Wait briefly for the first local sample, never indefinitely for hardware.
        end=time.monotonic()+3
        while time.monotonic()<end:
            rows,status,error,prefs=runtime.dashboard_snapshot()
            if rows.get("system.memory",{}).get("reading") is not None: break
            time.sleep(.1)
        for line,_ in text_lines(*runtime.dashboard_snapshot()): print(line)
    finally:
        runtime.stop()
        runtime.thread.join(5)
