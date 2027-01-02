# SimplyDeck command center

Run `sd` or `simplydeck` as your normal user. The short name is an optional
symlink to the canonical command: an existing unrelated `sd` executable is
never overwritten or shadowed. If it already exists, use `simplydeck`.

Use Up/Down (or j/k) to navigate, Space to toggle ASCII `[x]` checkboxes,
A to select/clear all, Enter to confirm, Esc or q to cancel/back. Single-choice
menus use radio-style selections; the same selector is shared by the installer.
The shared terminal menu uses the custom SimplyDeck ASCII logo, with a compact\nheader when the display is too small. No logo is added to machine-readable\nnoninteractive command output. No selections execute on cancel. Changing operations ask for confirmation one
at a time, and commands are run in the foreground; no new periodic daemon is
installed or enabled by the CLI. Use Ctrl+C to interrupt a foreground operation.

## Unattended usage

```sh
sd --list
sd power --list
sd status --select snapshot
sd clean --select preview,apt --dry-run
sd backup --select create --apply
sd gps --select record --value 120 --apply
sd theme --select set --value green --apply
sd theme --select enable --apply
sd theme --select disable --apply
```

For a parameterized action, supply one `--value` value per invocation. Multiple
nonparameterized actions can be separated by commas or selected with repeated
`--select`. Without `--apply`, changing actions show a plan. With `--dry-run`,
no selected action runs. Read operations can contact a device/network only when
explicitly selected. Do not use sudo for the entire CLI; actions that need
elevation invoke sudo themselves. Running a command without explicit actions
opens the checkbox menu. For unattended package maintenance, existing apt and
sudo policies still apply; the CLI does not force acceptance of package prompts.

## Commands

See [dashboard configuration](DASHBOARD.md) for both native frontends, custom monitoring inputs and login preferences.

| Command | Implemented operations |
| --- | --- |
| `doctor` | Installation/configuration check, hardware discovery, service status, repair |
| `update` | APT preview/upgrade (no package removals), official repository refresh, local reinstall, EEPROM status/stage supported Pi update, application rollback |
| `backup` | List/create private backups, restore validated provider TOML, revert previous TOML |
| `power` | Battery and governor status, optional power-profiles-daemon profiles, volatile CPU governor with restore, PowerTOP diagnosis |
| `login` | Enable/disable the SimplyHost-themed physical login chooser, check status, preview locally |
| `dashboard` | Shared TUI/Qt monitoring cards, snapshot, TOML path, validate/apply/rollback |
| `desktop` | Session/output status, start Labwc, launch Qt dashboard, manage desktop/autostart in installer |
| `clean` | Storage/cache preview and APT archive cleanup only; no automatic deletion of personal files |
| `status` | System snapshot, 3-second foreground monitor, top |
| `wifi` | Status, Wi-Fi list and explicit connection through existing NetworkManager |
| `network` | Addresses, routes, listening sockets, DNS resolution, bounded ping |
| `vpn` | WireGuard status and existing profile up/down |
| `hotspot` | Active connection status, NetworkManager hotspot start/stop |
| `ssh` | List ~/.ssh/config aliases and open a connection |
| `bluetooth` | Known devices, bounded scan, pair/connect/disconnect explicit address |
| `hardware` | Read-only USB, serial, I2C, GPIO and power endpoint discovery; recent kernel log |
| `gps` | Local GPSD fix and timed private GPX route recording |
| `mesh` | Meshtastic nodes/info and explicit text transmission using a known serial endpoint |
| `sensors` | On-demand readings from configured environmental, motion and power providers, with provenance |
| `arduino` | Stable ports, bounded serial monitor, Arduino CLI board detection when installed |
| `maps` | List/import existing offline map files and open them in QGIS |
| `weather` | On-demand local environmental readings and hardware discovery |
| `radio` | Stable endpoints, Meshtastic information, bounded serial reception |
| `notes` | List and edit private Markdown field notes |
| `files` | List directories or browse with Ranger |
| `sync` | Preview/upload notes, tracks and maps over rsync/SSH, no overwrite/delete |
| `security` | Read YubiKey/FIDO information; no enrollment or login policy changes |
| `apps` | List, status and manage existing dependency-aware module catalogue |
| `display` | Wayland outputs, brightness device list, explicit brightness setting |
| `theme` | ASCII header, optional managed Bash prompt/header with backup and removal, color selection |

## Dependencies, safety and limitations

The base CLI uses the Python standard library and curses. Additional programs
are optional; use `sd apps` to install the existing modules or the new
`field_tools`, `display_tools` or `power_profiles` modules. They are excluded
from automatic presets. Wi-Fi and hotspot commands require NetworkManager
**already configured**; installing or replacing DietPi networking is deliberately
not automated. Network, VPN and hotspot operations can disconnect SSH. Perform
them locally if they affect the connection being used. Arduino CLI and
Pi EEPROM tools are used only if already available; no board flashing is
performed by Arduino or radio commands. EEPROM staging requires a supported
board and vendor tool and does not reboot automatically.

GPS relies on a configured local GPSD service with a fix. Sensor and weather
commands only sample explicitly configured provider definitions; missing
hardware is reported, and simulated readings are marked. Meshtastic requires
the optional Meshtastic module and explicit stable USB path; serial tools can
reset certain boards. No generic RF tuning or transmit automation is supplied.

Display and CPU power controls depend on kernel and hardware support.
The CPU governor action saves the previous governor and applies a runtime-only
change; use the restore action if needed. Power profiles work only when a
compatible installed daemon provides them. Desktop management does not change
boot/login settings. Configuration restore supports validated provider TOML;
the full backup retains SQLite history for manual recovery and does not silently
replace a live database. No credentials or private files should be committed.

Maps must be acquired separately and imported locally; there is no automatic
tile download. Synchronization uploads to an explicit SSH destination; no
SimplyHost endpoint is assumed. It does not perform bidirectional conflict
resolution or transfer secrets/account configuration automatically. Notes,
GPX routes and maps are private local artifacts under
`$XDG_DATA_HOME/simplydeck` (default `~/.local/share/simplydeck`); sync is
opt-in and routes can reveal sensitive location history. The Bash theme only
modifies a marked block and preserves a private backup.

Tested through offline unit tests and terminal interaction tests; physical Pi,
sensor, display and network checks must be done on the intended hardware.

## Local login chooser (opt-in)

Run as the intended normal user (for Patrick, `pchrisoc`):

```bash
sd login --select enable --apply
sd login --select status
```

Log out and log in on physical VT1. The welcome screen shows the SimplyHost
logo and local hostname, uptime, CPU temperature, RAM and root disk usage.
Choose the single **No GUI** checkbox (default) or **GUI** checkbox with arrows
and Space, then Enter. Escape or Ctrl+C falls back to the terminal. The GUI
runs Labwc in the foreground and starts the dashboard automatically; exiting
returns to the same shell. Use Super+Enter for Foot and Super+Space for Fuzzel.

The user-local login hook is installed into the active Bash login profile with
a private backup. It only invokes the menu on physical tty1, not SSH, other
virtual consoles or graphical terminal windows. Bash's standard login
profile behavior is preserved. No automatic login, display-manager change,
boot-target change, or sudo policy is applied. On a Pi already booting a
graphical login, choose manual console login using DietPi's settings first.

The login session uses a separate managed Labwc configuration, so an existing
personal Labwc/Foot profile remains unchanged. Foot uses SimplyHost's captured
Solarized Dark iTerm2 palette, Labwc/Fuzzel and the dashboard use the navy
Neovim palette, and the Linux VT uses its 16-color approximation. The
lightweight prompt does not depend on a prompt engine or Git subprocess.
Install the optional SimplyHost fonts module for the exact JetBrains Mono
Nerd Font. Applications with their own independent themes may not inherit
these settings. A graphical selection requires the desktop module and a local
logind session; failure to start prints a message and returns to the terminal.

To disable and preserve the generated assets:

```bash
sd login --select disable --apply
```

Manual local preview: `sd login --select choose --apply`. Existing SSH
sessions remain untouched. Backups are under
`$XDG_STATE_HOME/simplydeck/login-backups` or `~/.local/state/simplydeck/login-backups`.
