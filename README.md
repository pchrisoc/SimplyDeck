# SimplyDeck

An offline-first, **Google-free**, native Raspberry Pi 4 field computer built on DietPi ARM64, Labwc/Wayland, Python and Qt Widgets. The native user interface does **not** use Chromium, Electron, Qt WebEngine or Google services.

## Installation

Flash an official [DietPi ARM64 Raspberry Pi image](https://dietpi.com/), boot, finish first-boot setup and preserve console/SSH recovery access.

```sh
sudo apt update && sudo apt install -y git
git clone https://github.com/pchrisoc/SimplyDeck.git
cd SimplyDeck
sudo bash install/install.sh --dry-run
sudo bash install/install.sh --apply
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
| Hardware adapters | GPSD, Linux GPIO character device, I²C/SPI, Meshtastic serial (planned) |
| Persistence | SQLite WAL (planned for sensor histories) |
| Optional browser | Firefox ESR (Gecko) |
| Optional hardware security | YubiKey FIDO2 / OpenSSH, never mandatory |
| Networking | Local only by default, WireGuard optional |

The present application displays **real CPU temperature, RAM and uptime**, while displaying honest unavailable states for unconnected GPS/LoRa/sensors. It is a functioning early scaffold, not a completed hardware-specific sensor suite.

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
