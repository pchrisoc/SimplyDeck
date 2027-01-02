# SimplyDeck interactive setup, verification and recovery

Complete DietPi first boot on the Raspberry Pi 4 (64-bit Debian 13 preferred).
Keep a working console and SSH recovery route. Run the setup **as your regular
user**, e.g. `pchrisoc`, not under sudo. It asks for sudo only for OS packages
and application releases. It does not recreate users or change the hostname,
Wi-Fi, SSH authentication, firewall rules, login policy, or boot configuration.
An administrator is required for the initial package install. Python 3.11+
(curl, CA certificates and tar) are required by the bootstrap.

## Start the menu

From a checked-out repository:

```sh
bash install/simplydeck.sh
```

Standalone bootstrap (the same menu is served from SimplyHost's scripts site):

```sh
curl -fsSL https://scripts.simplyhost.org/simplydeck.sh -o /tmp/simplydeck.sh
bash /tmp/simplydeck.sh
```

If that site has not deployed the current script, use the repository bootstrap:

```sh
curl -fsSL https://raw.githubusercontent.com/pchrisoc/SimplyDeck/main/install/simplydeck.sh -o /tmp/simplydeck.sh
bash /tmp/simplydeck.sh
```

The bootstrap downloads the repository's main branch into a disposable
directory, with bounded retries, or honors a leading `--ref=COMMIT_SHA`
to pin a known revision. It also supports piping to Bash—the menu reads
/dev/tty rather than the script's standard input. Rerun the bootstrap for
updates from GitHub; `simplydeck-setup` opens the locally installed menu
and uses the installed release's source, so it also works offline for status,
configuration and backup.

The menu offers recommended, minimal, desktop, headless hardware, full standard,
custom, update, repair, module deselection, release rollback, status, backups,
validated provider TOML activation and config rollback. Select extra modules
with comma/space-separated numbers, review the dependency-expanded plan and
confirm. No authentication or startup selections are implicit. All presets are
additive to installed modules; deselect existing modules through the removal
action rather than accidentally replacing earlier choices.

## Unattended setup and module catalogue

Without an explicit `--apply`, command-line changes are previews:

```sh
bash install/simplydeck.sh --list
bash install/simplydeck.sh --profile simplydeck --dry-run
bash install/simplydeck.sh --profile simplydeck --apply
bash install/simplydeck.sh --modules desktop,fonts,neovim,meshtastic --apply
bash install/simplydeck.sh --action update --apply
bash install/simplydeck.sh --action repair --apply
simplydeck-setup --action status
```

An unattended invocation without a controlling terminal needs already-authorized
noninteractive sudo. Otherwise it fails rather than waiting for a password.
The setup checks Debian architecture (arm64/amd64), verifies apt candidates,
simulates the package plan, rejects conflicting removals or new Chromium,
Electron, Qt WebEngine and Google Chrome packages, and installs only selected
dependencies. apt package defaults may start services (e.g. GPSD or Bluetooth);
review their state and network/device access. No service or firewall rules are
intentionally customized by SimplyDeck.

| Module | What is installed/configured |
|---|---|
| base | runtime, config utilities, automatic read-only system telemetry |
| wayland | labwc, foot, fuzzel, Mesa, file manager, session tools |
| desktop | Qt Widgets binding and Wayland platform plugin (requires wayland) |
| fonts | verified JetBrainsMono Nerd Font Mono (4 styles, user-local) |
| xwayland | optional X11 application compatibility |
| neovim | pinned existing SimplyHost installer, no forced launch |
| browser | Firefox ESR |
| development | C/C++, CMake, Python venv, search tools |
| gps | GPSD and clients; device not auto-configured |
| radio | LoRa/serial adapter prerequisites |
| meshtastic | optional isolated pinned Python CLI, no radio access during installation |
| sensors | serial/I2C/GPIO tools for environment, air quality, UV, motion, IMU |
| arduino | serial JSON / USB integration prerequisites, no flashing |
| power | power/battery diagnostic tools, no tuning |
| maps | QGIS if apt dependency policy permits; map datasets not downloaded |
| network | WireGuard, SSH client and diagnostics; no network changes |
| bluetooth | Bluetooth tools; optional |
| security | optional FIDO2/YubiKey tools, no enrollment |
| firewall | nftables tools, no rule configuration |
| collector | optional user service templates; not enabled automatically |
| autostart | explicitly opt in to launching the dashboard inside labwc; no auto-login |

The recommended SimplyDeck profile selects desktop/fonts/Neovim, Firefox,
development, GPS/radio/sensors/Arduino, power, networking and collector tools.
Meshtastic, large maps, Bluetooth, XWayland, firewall, YubiKey and dashboard
autostart remain explicit choices. The full standard profile adds XWayland;
sensitive or large extras are still opt-in.

## Launch Wayland

From the **physical Pi console**, as your regular user, after any necessary
re-login for the systemd/seat session:

```sh
dbus-run-session labwc
```

Use the right-click menu to open foot, fuzzel or the SimplyDeck dashboard.
Alternatively run `simplydeck-launch` from foot. Verify your DRM/KMS driver,
active seat, GPU and display on the real device; the installer does not edit
DietPi boot overlays, enable login automation or guarantee a working physical
display. The native console remains available. Nerd Font icons are supported
in foot, not generally on the kernel TTY. Existing custom foot/labwc files
are preserved; if you already have a foot configuration, set
`font=JetBrainsMono Nerd Font Mono:size=12` yourself if desired.

The dashboard's Qt offscreen smoke test runs before switching the application
release. It uses an isolated empty config, not your physical sensors.
The user's actual configuration is validated separately.

## Hardware and security

The setup lists stable serial paths without opening ports, scanning I2C/SPI or
flashing devices. Copy the generated private example at
`~/.config/simplydeck/config.example.toml`, edit the providers for your real
hardware, then validate and apply it:

```sh
simplydeck-config validate my-deck.toml
simplydeck-setup --action configure --config my-deck.toml --apply
simplydeck-config rollback
```

Only explicitly enabled providers access hardware; config is version 1 TOML,
and invalid changes preserve the last valid runtime configuration. See
[provider SDK](PLUGINS.md) for GPSD, serial JSON, sysfs, trusted command,
atomic JSON file, and simulation. Hardware models, pin assignments, sensor
drivers, firmware and configuration are intentionally not guessed. You may
need a separately reviewed device permission change (e.g. dialout group),
then log out/in. Meshtastic CLI, when selected, is available at
`~/.local/bin/simplydeck-meshtastic` and installed from PyPI in a dedicated
versioned venv; transitive dependencies are resolved at install time. It is
not a built-in dashboard mesh provider. Use an adapter implementing the SDK.
The runtime retries disappearing/reappearing configured providers. Do not run
the headless collector and GUI against the same serial port. Start the opt-in
unit only after configuration and manual validation:
`systemctl --user daemon-reload && systemctl --user enable --now simplydeck-runtime`.

**YubiKey:** the optional security module installs tools only. For example,
after verifying support and connecting your key, run as the normal user:

```sh
ssh-keygen -t ed25519-sk -O verify-required -f "$HOME/.ssh/id_simplydeck_sk"
```

Do not overwrite an existing key, disable any password/recovery login, alter
PAM or change SSH server policy from this installer. Test in an independent
session, keep a second key or another recovery method, and share only the .pub
key. [Official Yubico guidance](https://developers.yubico.com/SSH/Securing_SSH_with_FIDO2.html).

## Backup, repair, removal and rollback

```sh
simplydeck-setup --action backup --apply
simplydeck-setup --action remove --modules autostart,neovim --apply
simplydeck-setup --action rollback --apply
simplydeck-setup --action config-rollback --apply
simplydeck-setup --action status
```

Backups are private under XDG_STATE_HOME/simplydeck/backups (default
~/.local/state); configuration and relevant user UI files are copied, SQLite
history uses its online backup API. Keep an independent OS image backup too.
Application releases and module selections are kept under /opt/simplydeck;
current and previous links allow application rollback. The installer serializes
privileged installation and validates releases before pointer switching.
If rollback was interrupted and rollback-pointers exists, inspect those recorded
paths and current/previous as an administrator before resuming. Rollback does
not revert apt, fonts, Neovim or live provider configuration; the latter has
its own rollback. If rolled back to a release predating the menu, use the
remote bootstrap. Backups and older releases are retained, not auto-pruned.

Deselecting modules preserves shared apt packages, user configs and history.
It removes the managed dashboard autostart block, unchanged dashboard launcher
and managed Meshtastic command when applicable. Existing independent collector
services and user configurations are not stopped or removed automatically;
stop unwanted services and disable/remove providers explicitly. The installer
does not claim to revert an entire operating system. Actual package purging
requires manual apt review. Failed user-local module steps are recorded in
installation.toml and repair retries them; a system package failure may leave
apt changes but no new application release. Re-run repair after DNS/disk issues.

Legacy privileged `sudo bash install/install.sh --apply --profile=desktop`
still installs package/application modules, but does not perform the normal-user
font, Neovim or UI configuration steps—use the new menu instead.

## Test

```sh
python3 -m unittest discover -s tests -v
python3 -m compileall -q simplydeck install
python3 -m simplydeck.config validate config/example.toml
python3 -m simplydeck.manifest
python3 -m simplydeck.discovery
QT_QPA_PLATFORM=offscreen python3 -m simplydeck --smoke-test
```

The regression tests use temporary directories and simulated devices, not
privileged package installation or physical ARM64 hardware.

## Terminal control center

Run `sd` or `simplydeck` after updating. Arrow keys navigate, Space toggles
checkboxes, Enter confirms and Esc cancels. For unattended selection use the
existing profile/module flags or the CLI action flags described in [CLI.md](CLI.md).
The installer will not replace an unrelated short-name executable.
