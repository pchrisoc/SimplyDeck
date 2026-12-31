#!/usr/bin/env bash
# Debian/DietPi profiles. Never modifies authentication or network settings.
set -Eeuo pipefail
DRY=1; ROLLBACK=0; PROFILES=(base)
for arg in "$@"; do
  case "$arg" in
    --apply) DRY=0;;
    --dry-run) DRY=1;;
    --rollback) ROLLBACK=1;;
    --profile=*) PROFILES+=("${arg#*=}");;
    --with-firefox) PROFILES+=(browser);;
    --with-yubikey) PROFILES+=(security);;
    --with-meshtastic) PROFILES+=(radio);;
    --help|-h) echo 'Usage: install.sh [--apply|--dry-run] [--profile=desktop|gps|radio|sensors|maps|security|browser|network] [--rollback]'; exit 0;;
    *) echo "Unknown option: $arg" >&2; exit 2;;
  esac
done
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREFIX=/opt/simplydeck
case "$(dpkg --print-architecture)" in arm64|amd64) ;; *) echo "Unsupported Debian architecture" >&2; exit 1;; esac
grep -Eqi 'debian|dietpi|raspbian' /etc/os-release || { echo "Debian-compatible OS required"; exit 1; }
PACKAGES=()
DESKTOP=0
for profile in "${PROFILES[@]}"; do
  case "$profile" in
    base) PACKAGES+=(python3 git);;
    desktop) DESKTOP=1; PACKAGES+=(labwc foot fuzzel waybar mako-notifier swaybg swaylock pcmanfm-qt);;
    gps) PACKAGES+=(gpsd gpsd-clients);;
    radio) PACKAGES+=(python3-serial python3-venv);;
    sensors) PACKAGES+=(python3-serial python3-smbus i2c-tools gpiod);;
    maps) PACKAGES+=(qgis);;
    security) PACKAGES+=(openssh-client fido2-tools yubikey-manager);;
    browser) PACKAGES+=(firefox-esr);;
    network) PACKAGES+=(wireguard-tools);;
    *) echo "Unknown profile: $profile" >&2; exit 2;;
  esac
done
if (( DESKTOP )); then
  if apt-cache show python3-pyside6.qtwidgets >/dev/null 2>&1; then
    PACKAGES+=(python3-pyside6.qtwidgets python3-pyside6.qtcore)
  else
    PACKAGES+=(python3-pyqt6)
  fi
fi
printf 'Profiles: %s\nPackages: %s\n' "${PROFILES[*]}" "${PACKAGES[*]}"
if (( DRY )); then echo "Dry run; rollback=$ROLLBACK. No modifications."; exit 0; fi
(( EUID == 0 )) || { echo 'Run --apply via sudo.' >&2; exit 1; }
install -d -m 0755 "$PREFIX/releases"
exec 9>"$PREFIX/install.lock"
flock -x 9
switch() { ln -s "$1" "$PREFIX/.link.$$"; mv -Tf "$PREFIX/.link.$$" "$PREFIX/$2"; }
if (( ROLLBACK )); then
  [[ -L "$PREFIX/previous" && -L "$PREFIX/current" ]] || { echo 'No previous release'; exit 1; }
  old="$(readlink "$PREFIX/current")"; prev="$(readlink "$PREFIX/previous")"
  switch "$prev" current; switch "$old" previous
  echo 'Application release rolled back; OS packages unchanged.'; exit 0
fi
apt-get update
for package in "${PACKAGES[@]}"; do apt-cache show "$package" >/dev/null 2>&1 || { echo "Unavailable: $package"; exit 1; }; done
plan="$(apt-get -s --no-install-recommends install "${PACKAGES[@]}")"
if grep -Eiq '^Inst (chromium[^ ]*|electron[^ ]*|[^ ]*qt[56]?webengine[^ ]*|google-chrome[^ ]*) ' <<<"$plan"; then
  echo 'Refusing Chromium/Electron/QtWebEngine dependency; choose another profile.' >&2; exit 1
fi
apt-get install -y --no-install-recommends "${PACKAGES[@]}"
python3 -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
release="$(mktemp -d "$PREFIX/releases/release.XXXXXXXX")"
chmod 0755 "$release"
cp -a "$ROOT/simplydeck" "$release/"
printf '%s\n' "${PROFILES[@]}" > "$release/profiles"
(cd "$release"; python3 -m compileall -q simplydeck; python3 -m simplydeck.health >/dev/null)
if (( DESKTOP )); then
  python3 -c 'import importlib.util as i; assert i.find_spec("PySide6") or i.find_spec("PyQt6")'
fi
if [[ -L "$PREFIX/current" ]]; then switch "$(readlink "$PREFIX/current")" previous; fi
switch "$release" current
install -m 0755 "$ROOT/install/simplydeck-launch" /usr/local/bin/simplydeck-launch
install -m 0755 "$ROOT/install/simplydeck-config" /usr/local/bin/simplydeck-config
install -m 0755 "$ROOT/install/simplydeck-runtime" /usr/local/bin/simplydeck-runtime
echo 'Installed. Launch desktop as a normal user if selected. No login or YubiKey policies changed.'
