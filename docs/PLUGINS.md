# Provider SDK v1

The core knows capabilities, not model numbers. Run `python3 -m simplydeck.manifest` for supported quantity names, units, provider kinds, settings types, and dependencies. There are deliberately no write/control commands in v1; no provider can advertise or invoke an unsupported command.

Every configured provider has a unique ID, API version 1, capabilities, priority, interval, timeout (max 30 seconds), stale threshold, and typed settings. Data has a source, value, timestamp (Unix UTC seconds), unit and quality. The core assigns source from the configured ID. Healthy readings outrank degraded or stale readings; equal-quality readings prefer the highest priority, then lexical ID. Simulation is always degraded and visibly marked. Never use simulated or stale data for safety decisions.

## Supported transports

- system: real Linux telemetry, always enabled.
- gpsd: read-only GPSD JSON WATCH/TPV, explicitly configured host/port. GNSS without UTC fix is unavailable.
- serial_json: newline-delimited JSON, explicit /dev/serial/by-id or by-path and baud, requires pyserial. The external microcontroller must implement this protocol.
- http_json: bounded, read-only HTTPS JSON endpoint with declarative numeric paths, optional private bearer file, no redirects; HTTP only on localhost without a token. See [dashboard configuration](DASHBOARD.md).
- json_file: reads an atomic local JSON file; ideal for vendor-specific drivers or sandboxed services.
- command: trusted absolute executable, explicit argv; JSON config on stdin, array on stdout, no shell. It runs as the dashboard user, not a security sandbox. Do not configure untrusted programs.
- simulation: explicitly configured values, never treated as real measurements.

Example adapter response (generate a current timestamp, not the example number):

```json
[{"capability":"environment.temperature","value":294.15,"unit":"K","timestamp":1760000000,"quality":"healthy"}]
```

A driver may be independently installed anywhere. For I2C/SPI, Meshtastic, battery and IMU hardware with a proprietary protocol, implement a trusted executable or standalone service emitting that contract. Configure explicit bus/address/pin settings in the adapter, and never perform arbitrary discovery by writing to hardware. Use `python3 -m simplydeck.discovery` to list existing stable udev serial device paths; it never opens ports. Configure one of these paths. Driver workers retry automatically with backoff, including a disappearing/reappearing path.

For a blocking/vendor driver prefer its own service. Example template in install/systemd: install the unit into ~/.config/systemd/user/, install your adapter executable in ~/.local/libexec/simplydeck/NAME, then start the instance with systemctl --user enable --now simplydeck-adapter@NAME. The argument to the executable is the output path; configure json_file to its actual absolute runtime path (normally /run/user/UID/simplydeck-NAME/readings.json). Write using temp+rename, limit output to 64 KiB. The template is a reliability baseline, not a security boundary; genuinely untrusted code requires a dedicated restricted OS user/service, permissions and device allowlist reviewed for the hardware.

## Configuration lifecycle

Copy config/example.toml to a private editable file and enable only applicable providers. Run simplydeck-config validate FILE then simplydeck-config apply FILE as the dashboard user; files live under XDG_CONFIG_HOME (default ~/.config/simplydeck). Use separate configuration per deck/user. The dashboard notices changes automatically. Invalid changes preserve the running last-valid configuration; simplydeck-config rollback switches to the previous validated file. Keep secrets in your OS credential store or external service; do not commit live configuration.

History lives in XDG_STATE_HOME/simplydeck/history.sqlite (WAL, configurable retention). Removing providers does not delete their history. Back up using SQLite's backup API, not by copying an active database alone. Provider failures are isolated from UI; subprocesses are timed out and terminated. Sampling is periodic; the UI does not block on peripheral access.

Physical hardware-specific adapter implementations and permissions must be verified on the actual selected boards. The generic contract does not imply every chip is supported.

### Linux kernel sensor drivers and headless use

The `sysfs` adapter reads only explicit kernel-exposed scalar attributes under /sys. It applies configured scale and offset to convert each reading to the canonical capability unit. Example for a kernel thermal zone (change the path and capability to match the actual hardware):

```toml
[[providers]]
id = "ambient"
kind = "sysfs"
api_version = 1
capabilities = ["environment.temperature"]
[providers.settings.channels."environment.temperature"]
path = "/sys/class/hwmon/hwmon0/temp1_input"
scale = 0.001
offset = 273.15
```

Kernel hwmon numbering can change; point to a stable device-specific sysfs path once identified. Drivers that expose power supply, IIO or hwmon attributes can use the same approach.

On a deck without a display, run `simplydeck-runtime --once` for a local snapshot or `simplydeck-runtime` for continuous collection. Optional systemd user service in install/systemd. The headless collector and both dashboard frontends share a per-user/per-configuration local collection lock and snapshots; concurrent frontends do not open the same serial device twice. Avoid direct radio/serial/debug commands or unrelated processes against a port already collected. Declare custom numeric capabilities with the [dashboard metrics table](DASHBOARD.md).
