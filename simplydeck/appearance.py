"""SimplyHost's captured iTerm2 dark and custom Neovim palettes."""
# Source: pchrisoc/simplyhost scripts/iterm2.sh dark profile.
SOLARIZED = ("073642", "DC322F", "859900", "B58900", "268BD2", "D33682", "2AA198", "EEE8D5",
             "002B36", "CB4B16", "586E75", "657B83", "839496", "6C71C4", "93A1A1", "FDF6E3")
TERMINAL_BG = "002B36"
TERMINAL_FG = "A3B6B8"
TERMINAL_CURSOR = "839496"
TERMINAL_SELECTION = "073642"
TERMINAL_SELECTION_FG = "93A1A1"
# Source: pchrisoc/simplyhost config/nvim/lua/plugins/colorscheme.lua.
NAVY = {"bg": "#102A43", "panel": "#0B2135", "deep": "#081C2D", "fg": "#D9EAF7",
        "muted": "#A8C9DF", "blue": "#82C5ED", "cyan": "#A1DCE5",
        "highlight": "#245A81", "border": "#37688A", "warning": "#D8BE85"}


def foot_ini(font):
    colors = "\n".join(f"{'regular' if i < 8 else 'bright'}{i % 8}={color.lower()}"
                       for i, color in enumerate(SOLARIZED))
    return (f"[main]\nfont={font}:size=12\npad=8x8\n\n[cursor]\n"
            f"style=block\nblink=no\ncolor={TERMINAL_BG.lower()} {TERMINAL_CURSOR.lower()}\n\n[colors]\n"
            f"background={TERMINAL_BG.lower()}\nforeground={TERMINAL_FG.lower()}\n"
            f"selection-background={TERMINAL_SELECTION.lower()}\nselection-foreground={TERMINAL_SELECTION_FG.lower()}\n"
            f"{colors}\n")


def linux_console_palette():
    # The physical Linux VT has only 16 colors and no independent default
    # foreground/background. Assign slots 0 and 7 to the captured defaults.
    colors = list(SOLARIZED)
    colors[0], colors[7] = TERMINAL_BG, TERMINAL_FG
    return "".join(f"\033]P{i:x}{color.lower()}" for i, color in enumerate(colors)) + "\033[0m\033[37;40m"
