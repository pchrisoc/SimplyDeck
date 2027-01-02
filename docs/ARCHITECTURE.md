# Architecture and protocol policy

## Stack
- DietPi ARM64 / Raspberry Pi 4 / Debian packages.
- Labwc Wayland compositor, DRM/KMS, Mesa where supported; Openbox/X11 is a compatibility fallback.
- Native Qt Widgets / PySide6 and standard-library curses terminal dashboard; common versioned TOML card layout and numeric provider data model. **Do not introduce Chromium, Electron, Google APIs or Qt WebEngine**.
- Lightweight Python hardware service adapters, Qt signals or Unix sockets for local communication.
- SQLite with WAL for sensor history; bounded retention and backups.
- GPSD for GNSS, Linux GPIO character interface, I²C/SPI, USB CDC/serial, optional Meshtastic compatible LoRa adapter.
- MQTT 5 only if multiple independent processes need messaging. Do not add an always-on broker without a demonstrated use.
- Loopback or Unix socket for optional local API. Remote access only behind an authenticated VPN/reverse proxy, TLS 1.3 where applicable.
- IPv6/IPv4 dual stack, WireGuard optional; use interoperable standards, avoid forcing HTTP/3/QUIC if unsupported.
- SSH Ed25519; **optional** YubiKey FIDO2 OpenSSH support. Never disable recovery authentication by default.
- systemd user services, journald with bounded retention, feature-gated daemon startup.

See [dashboard configuration](DASHBOARD.md) and [provider SDK](PLUGINS.md) for implemented contracts and lifecycle.

## Security
Default deny inbound remote services. No secrets in code or Git history. Require explicit opt-in for remote API exposure, radio configuration, account authentication changes, encryption key enrollment and network actions.

## Remaining hardware integration
- Select actual LoRa/GNSS boards, sensor ICs, pinout, power rails and safe voltage levels.
- GPSD and generic serial/file/process adapters implemented with disconnect recovery; implement vendor-specific Meshtastic, environmental, compass/IMU, UV and power adapters against SDK v1.
- Integrate offline map tiles with a non-Chromium rendering path, respecting licensing.
- Implement low-battery shutdown and optional automatic data synchronization to homelab.
- Validate package availability, GPU/display driver behavior, actual idle power, boot speed, graphics performance and filesystem durability on Raspberry Pi 4.
- Add integration tests with real hardware. Do not show simulated hardware readings as measurements.

## Design principles
Offline-first, reliable, low-power, open-source, minimal background services, mature protocol versions, opt-in hardware security and reproducible installation.
