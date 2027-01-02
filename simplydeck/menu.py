"""Shared, dependency-free terminal selector; ASCII checkboxes work over SSH."""
import curses
import os
import sys

from .branding import menu_logo


def choose(items, title, defaults=(), multiple=True, *, exclusive_checkbox=False, details=()):
    """Items are (stable ID, label) pairs. Cancellation returns None."""
    if exclusive_checkbox and multiple:
        raise ValueError("Exclusive checkbox requires single-choice mode")
    if not items:
        return []
    if os.environ.get("TERM") in (None, "", "dumb"):
        raise ValueError("Interactive menus require a terminal; use explicit command options")
    ids = [key for key, _ in items]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate menu IDs")

    def screen(stdscr):
        try:
            curses.curs_set(0)
        except curses.error:
            pass
        stdscr.keypad(True)
        cursor = 0
        selected = set(defaults).intersection(ids) if multiple or exclusive_checkbox else set()
        if exclusive_checkbox:
            choice = next((key for key in ids if key in selected), ids[0])
            selected = {choice}
            cursor = ids.index(choice)
        heading_style = curses.A_BOLD
        focus_style = curses.A_REVERSE
        try:
            if curses.has_colors():
                curses.use_default_colors()
                curses.init_pair(1, curses.COLOR_CYAN, -1)
                curses.init_pair(2, curses.COLOR_BLACK, curses.COLOR_CYAN)
                heading_style |= curses.color_pair(1)
                focus_style = curses.color_pair(2) | curses.A_BOLD
        except curses.error:
            pass
        while True:
            stdscr.erase()
            h, w = stdscr.getmaxyx()
            def line(y, value, style=0):
                if 0 <= y < h and w > 1:
                    try:
                        stdscr.addnstr(y, 0, value, w - 1, style)
                    except curses.error:
                        pass
            info = [str(item) for item in details][:max(0,h-8)]
            branding = menu_logo(h-len(info), w)
            for y, artwork in enumerate(branding):
                line(y, artwork, heading_style)
            top = len(branding)
            line(top, " SIMPLYDECK / " + title.upper(), heading_style)
            for offset, item in enumerate(info,1):
                line(top+offset, " "+item)
            top += len(info)
            if multiple:
                controls = " Up/Down Move | Space Toggle | Enter Confirm | Esc Back"
            elif exclusive_checkbox:
                controls = " Up/Down Move | Space Select | Enter Confirm | Esc Terminal"
            else:
                controls = " Up/Down Move | Enter Confirm | Esc Back"
            line(top+1, controls)
            if multiple:
                line(top+2, " A Select all / clear all")
            first = top + (3 if multiple else 2)
            count = max(1, h - first - 1)
            start = max(0, min(cursor - count + 1, len(items) - count))
            for i in range(start, min(len(items), start + count)):
                key, label = items[i]
                mark = ("[x]" if key in selected else "[ ]") if multiple or exclusive_checkbox else "(*)" if i == cursor else "( )"
                line(first + i - start, f" {mark} {label}", focus_style if i == cursor else 0)
            line(h-1, f" {len(selected)} selected | {cursor+1}/{len(items)}" if multiple else f" {cursor+1}/{len(items)}")
            stdscr.refresh()
            key = stdscr.getch()
            if key in (curses.KEY_UP, ord("k")):
                cursor = (cursor - 1) % len(items)
            elif key in (curses.KEY_DOWN, ord("j")):
                cursor = (cursor + 1) % len(items)
            elif key == curses.KEY_HOME:
                cursor = 0
            elif key == curses.KEY_END:
                cursor = len(items) - 1
            elif key == ord(" ") and multiple:
                selected.symmetric_difference_update({ids[cursor]})
            elif key == ord(" ") and exclusive_checkbox:
                selected = {ids[cursor]}
            elif key in (ord("a"), ord("A")) and multiple:
                selected = set() if len(selected) == len(ids) else set(ids)
            elif key in (10, 13, curses.KEY_ENTER):
                return [i for i in ids if i in selected] if multiple or exclusive_checkbox else [ids[cursor]]
            elif key in (27, ord("q")):
                return None
    # Also support curl | bash on a real SSH/console TTY, without treating
    # piped script data as keypresses. Restore standard descriptors on exit.
    if sys.stdin.isatty() and sys.stdout.isatty():
        return curses.wrapper(screen)
    try:
        fd = os.open("/dev/tty", os.O_RDWR)
    except OSError:
        raise ValueError("Interactive menus require a controlling terminal") from None
    saved = [os.dup(n) for n in (0,1)]
    try:
        sys.stdout.flush()
        for n in (0,1): os.dup2(fd,n)
        return curses.wrapper(screen)
    finally:
        for n,old in enumerate(saved):
            os.dup2(old,n); os.close(old)
        os.close(fd)
