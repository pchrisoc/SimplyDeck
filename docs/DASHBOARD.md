# Configurable SimplyDeck login and dashboard

Both the low-power curses terminal dashboard and native Qt/Wayland dashboard
render the same ordered cards, values, source and quality. No browser, GUI
library or background service is required for terminal mode. The default
SimplyHost colors and SimplyDeck ASCII header remain unchanged.

## Start and configure

Run as your normal user (not sudo):

- `sd login --select enable --apply`: opt in to manual tty1 login chooser.
- `sd dashboard`: keyboard checkbox menu (arrows, Space, Enter, Esc).
- `sd dashboard --select terminal`: foreground live monitor; arrows/PgUp/PgDn
  scroll, Esc or q returns to the shell.
- `sd dashboard --select snapshot`: a one-shot textual display (waits briefly
  for local readings, not all potentially slow devices).
- `sd dashboard --select gui --apply`: open Qt in an existing graphical session.
  Choosing GUI at the physical login starts Labwc and this dashboard for you.
- `sd dashboard --select config`: print live and example TOML paths.

`simplydeck` and `sd` are equivalent. Configuration lives at
`~/.config/simplydeck/config.toml` (or the XDG config directory).
The installer supplies `config.dashboard.example.toml` (without overwriting your existing example); copy its relevant sections into
a private working copy of your current configuration, preserving existing
providers. New options are backwards compatible with version 1 files.

```sh
cp ~/.config/simplydeck/config.toml ~/deck-edit.toml
# Edit ~/deck-edit.toml using your editor
sd dashboard --select validate --value ~/deck-edit.toml
sd dashboard --select apply --value ~/deck-edit.toml --apply
sd dashboard --select rollback --apply
```

Apply validates the entire configuration before atomic replacement. Invalid
live edits retain the running last-valid settings; on cold start the saved
previous valid configuration is preferred over defaults. Dashboard cards and
refresh interval change automatically; login defaults apply at the next login.
Back up with the existing SimplyDeck backup action.

## Version 1 TOML layout

TOML is the YAML equivalent used by SimplyDeck: Python 3.11+ reads it with
the standard library, so no extra package is needed. All top-level fields
must appear before table declarations. This complete minimal example adds
ordered system and navigation cards:

```toml
version = 1
retention_days = 30

[login]
default = "terminal"
terminal_dashboard = false
show_system_info = true

[dashboard]
title = "SimplyDeck"
refresh_seconds = 2
auto_discover = true

[[dashboard.cards]]
id = "system"
title = "System"
metrics = ["system.temperature", "system.memory", "system.disk_used", "system.load_1m", "system.uptime"]

[[dashboard.cards]]
id = "navigation"
title = "GPS"
metrics = ["navigation.latitude", "navigation.longitude", "navigation.speed"]
```

`default` selects the checked option in the local login chooser; it does not
bypass authentication or automatically start a GUI. Esc always reaches the
shell. `terminal_dashboard = true` opens the TUI only after an explicit
No GUI selection; exiting returns to Bash. `show_system_info` controls local
host, uptime, temperature, RAM and disk welcome text. SSH and other VTs are
unchanged.

Cards have unique IDs; order in TOML is display order. Each metric must be
a known built-in capability or a declared custom numeric metric. Explicit
cards show missing/unconfigured values instead of disappearing. With
`auto_discover = true`, all remaining collected capabilities appear in
automatically generated cards; set false for a curated layout. Refresh is
0.5–60 seconds and independent of each provider's own sampling interval.

## Custom monitoring integration

Use standard GPS, serial JSON, sysfs, file, command or simulation providers
described in [PLUGINS.md](PLUGINS.md). Add arbitrary numeric metrics by declaring
their canonical units in a top-level `[metrics]` table, using lowercase
`custom.*` names. Providers may share a metric with failover priority. A
unit cannot override a standard capability. For example:

```toml
[metrics]
"custom.homelab.cpu" = "%"
"custom.homelab.latency" = "ms"

[[providers]]
id = "homelab"
kind = "http_json"
api_version = 1
enabled = false # explicitly enable after verifying the real endpoint and paths
capabilities = ["custom.homelab.cpu", "custom.homelab.latency"]
interval = 30
timeout = 5
stale_after = 90
[providers.settings]
url = "https://monitor.example.invalid/status"
# bearer_file = "/home/pchrisoc/.config/simplydeck/monitor.token"
[providers.settings.channels."custom.homelab.cpu"]
path = ["cpu", "percent"]
[providers.settings.channels."custom.homelab.latency"]
path = ["latency_ms"]
```

This is a generic read-only adapter to an explicitly configured JSON endpoint,
not a claim that a specific monitoring service uses those example keys.
Paths are ordered JSON object keys or array indices. Numeric strings are
accepted; optional scale and offset convert to canonical units. Optional
`timestamp_path` selects an upstream Unix-seconds numeric timestamp; otherwise
the timestamp is when the endpoint was sampled, not when the upstream sensor
measured the value. HTTPS verifies certificates; HTTP is only allowed for
localhost, with no bearer token. No redirects or environment proxy forwarding,
no cookies and no write endpoints. Tokens live in explicitly configured private
user-owned files, never in TOML or Git; keep sensitive query strings out of URLs.
Requests and responses are bounded by timeout and a 64 KiB limit.

Home Assistant, Prometheus, MQTT, n8n, custom boards or homelab monitoring can
use this generic contract where compatible; otherwise use an independently
installed trusted adapter emitting capability JSON, or an atomic local JSON
file from a separate service. No service-specific integration is automatically
installed or authenticated. No credentials, addresses, arbitrary bus probing,
or remote monitoring connections are configured by default.

## Lifecycle and power

The Qt UI, TUI and optional headless collector coordinate through a private
per-user/per-config local lock and snapshot. The first process owns the
collection engine; other processes read its snapshots and a follower takes
over when the owner closes. The runtime directory is normally logind's
XDG_RUNTIME_DIR; a private temporary fallback is available. No network
listener is created. Use the same config and account for all frontends.
Explicit direct serial/debug actions remain separate; avoid opening the same
hardware through these actions or another program while it is collected.
Disable unneeded providers or increase their intervals for battery operation.
Missing/stale/degraded/simulated data is labeled and must not be treated as
live healthy measurements. The existing SQLite history retains provider
provenance. Both dashboards show current numeric metrics; historical graphs,
alerts/rules, and device-specific write controls are future modules.
