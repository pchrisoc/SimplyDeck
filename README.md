# SimplyDeck

An offline-first, **Google-free**, native Raspberry Pi 4 field computer built on DietPi ARM64, Labwc/Wayland, Python and Qt Widgets. The native user interface does **not** use Chromium, Electron, Qt WebEngine or Google services.

## Installation

Flash an official [DietPi ARM64 Raspberry Pi image](https://dietpi.com/), boot, finish first-boot setup and preserve console/SSH recovery access.

```sh
sudo apt update && sudo apt install -y git
git clone https://github.com/pchrisoc/SimplyDeck.git
cd SimplyDeck
sudo bash install/install.sh --dry-run --profile=desktop
sudo bash install/install.sh --apply --profile=desktop
```

Launch `simplydeck-launch` from a configured Labwc session. See [installation and optional YubiKey guidance](docs/INSTALL.md) before enabling autostart.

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

Select only needed installation profiles: desktop, gps, radio, sensors, maps, security, browser, network. Base is headless. The installer retains the previous application release for rollback; apt packages are not rolled back. See [provider SDK](docs/PLUGINS.md), [modularity contract](docs/MODULARITY.md), and [example configuration](config/example.toml). Real vendor-specific board integrations and physical testing remain necessary.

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
