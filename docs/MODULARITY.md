# Modularity contract

SimplyDeck must boot without expansion hardware. Core and UI must depend on capabilities, never vendor models. Drivers are optional, independently installable and replaceable. No Google services, Chromium, Electron or Qt WebEngine.

## Interfaces

Use versioned capability contracts for navigation, mesh, environment, motion, power and authentication. Each provider declares ID, API version, capabilities, transport, dependencies and configuration schema. Readings carry SI units, timestamp, source and quality; distinguish missing, stale, degraded and healthy. Commands require explicit capability support. Multiple providers may coexist; select by configuration and priority, never by hardcoded model.

## Lifecycle

Discover USB/serial via udev stable identifiers; use explicit configuration for I2C/SPI and network endpoints. Never probe arbitrary buses destructively. Handle hotplug, timeouts, bounded retry/backoff and clean shutdown. Isolate driver failures from core; use separate systemd services for untrusted or blocking drivers. UI cards derive from capability availability, not hardware names. Preserve historical readings across replacements with source provenance.

## Configuration and portability

Keep versioned TOML configuration and per-device overrides outside source code. Validate before applying; retain last known good configuration. Separate base install from optional desktop, radio, GPS, sensor, maps and security profiles. Resolve dependencies per OS/architecture; ARM64 DietPi is the first target, not a permanent requirement. Prefer mature open standards (MQTT 5, Unix sockets, D-Bus, USB CDC, GPIO character device, TLS 1.3 where applicable). Negotiate supported versions; avoid custom cryptography. YubiKey enrollment is opt-in and never disables recovery access.

## Acceptance criteria

- Boot and show system status with zero peripherals.
- Swap two providers of the same capability without changing UI code.
- Unplug/reconnect a device without restarting the application.
- Reject incompatible plugin API versions and invalid configuration safely.
- Simulate missing, stale, malformed and failed readings in CI.
- Install only selected modules; remove a module without deleting its history.
- Preserve offline operation, secrets outside Git and rollback capability.

These are architectural requirements, not claims that all drivers or lifecycle features are implemented yet.
