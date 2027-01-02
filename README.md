# SimplyDeck

An offline-first, **Google-free**, native Raspberry Pi 4 field computer built on DietPi ARM64, Labwc/Wayland, Python and Qt Widgets. The native user interface does **not** use Chromium, Electron, Qt WebEngine or Google services.

## Installation

Flash an official [DietPi ARM64 Raspberry Pi image](https://dietpi.com/), boot
and finish first-boot setup. Run the separate multiple-choice setup as your
normal user (not sudo):

```sh
curl -fsSL https://scripts.simplyhost.org/simplydeck.sh -o /tmp/simplydeck.sh
bash /tmp/simplydeck.sh
```

Or from this checkout, `bash install/simplydeck.sh`. For unattended use,
`bash install/simplydeck.sh --profile simplydeck --dry-run` previews, and
`--apply` installs. Choose custom modules, repair, backup, deselection,
status or rollback. The installed `simplydeck-setup` menu manages the local
release; rerun the bootstrap for repository updates. Start `dbus-run-session
labwc` from the physical Pi console, then `simplydeck-launch`.
See [installation and optional YubiKey guidance](docs/INSTALL.md).

## Terminal command center

After installing, run `sd` (or `simplydeck`) for the terminal-native control
center. Use arrow keys to navigate, Space to toggle checkboxes, Enter to confirm,
and Esc to go back. All 30 command groups support explicit action selection
for automation. Try `sd --list`, `sd doctor --select check` or
`sd clean --select preview,apt --dry-run`. Changing actions require explicit
confirmation or `--apply`. See the [command reference](docs/CLI.md).

**Local login:** after installation use `sd login --select enable --apply` for the
SimplyHost-themed manual-console welcome menu, with terminal mode as the
safe default and optional Wayland dashboard. See [login details](docs/CLI.md#local-login-chooser-opt-in).

**Modular monitoring:** run `sd dashboard` for a checkbox menu or
`sd dashboard --select terminal` for live monitoring without graphics. Both
frontends use the same versioned TOML layout, custom numeric metrics, providers
and shared local collector. See [dashboard configuration](docs/DASHBOARD.md).

## Components

| Layer | Choice |
| --- | --- |
| Operating system | DietPi ARM64 (Debian) |
| Window manager | Labwc Wayland; Openbox/X11 fallback |
| Dashboard | Native Qt Widgets via PySide6 |
| Local system telemetry | Python standard library |
| Background tasks | systemd, opt-in |
| Hardware adapters | GPSD, serial JSON, external file/process, simulation; vendor adapters via SDK |
| Persistence | SQLite WAL with source provenance and retention |
| Optional browser | Firefox ESR (Gecko) |
| Optional hardware security | YubiKey FIDO2 / OpenSSH, never mandatory |
| Networking | Local only by default, WireGuard optional |

The dashboard shows real system telemetry and configured capabilities without hardcoding hardware models. Missing hardware does not prevent boot. Providers run in bounded independent subprocesses; the dashboard automatically reloads valid configuration and retries unavailable devices.

Select only needed modules from the shared installation catalogue. Base is headless; optional security, maps, Meshtastic, XWayland and autostart are explicit selections. The installer retains the previous application release for rollback; apt packages are not rolled back. See [provider SDK](docs/PLUGINS.md), [modularity contract](docs/MODULARITY.md), and [example configuration](config/example.toml). Real vendor-specific board integrations and physical testing remain necessary.

## Validation

```sh
python3 -m unittest discover -s tests -v
python3 -m compileall -q simplydeck
python3 -m simplydeck.health
```

## Security and recovery

No login methods are modified by the installer. Optional YubiKey tools do not enroll any key or disable other authentication. Keep at least one tested recovery method, ideally a second physical key. Do not commit secrets, SSH private key handles, credentials, or backups.

This repository is public. All added files must be safe for public distribution.

See [Architecture](docs/ARCHITECTURE.md) and [Install](docs/INSTALL.md). MIT licensed.
