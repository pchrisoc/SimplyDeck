#!/usr/bin/env bash
# Native DietPi ARM64 installer. Does not modify SSH, passwords, PAM, or network config.
set -Eeuo pipefail
DRY_RUN=1; FIREFOX=0; YUBIKEY=0; MESHTASTIC=0
for opt in "$@"; do
  case "$opt" in
    --apply) DRY_RUN=0;;
    --dry-run) DRY_RUN=1;;
    --with-firefox) FIREFOX=1;;
    --with-yubikey) YUBIKEY=1;;
    --with-meshtastic) MESHTASTIC=1;;
    -h|--help) echo "Usage: sudo bash install/install.sh [--dry-run|--apply] [--with-firefox] [--with-yubikey] [--with-meshtastic]"; exit 0;;
    *) echo "Unknown option: $opt" >&2; exit 2;;
  esac
done
if (( EUID != 0 )); then echo "Please run via sudo." >&2; exit 1; fi
if [[ "$(dpkg --print-architecture)" != "arm64" ]]; then
  echo "ARM64 hardware / OS required." >&2; exit 1
fi
if [[ ! -f /etc/os-release ]] || ! grep -Eqi 'debian|dietpi' /etc/os-release; then
  echo "Expected a Debian or DietPi distribution." >&2; exit 1
fi
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PACKAGES=(labwc foot fuzzel waybar mako-notifier swaybg swaylock pcmanfm-qt
  python3-pyside6.qtwidgets python3-pyside6.qtcore python3-venv
  python3-serial python3-smbus sqlite3 gpsd gpsd-clients
  git curl jq openssh-client libfido2-1)
(( FIREFOX )) && PACKAGES+=(firefox-esr)
(( YUBIKEY )) && PACKAGES+=(fido2-tools yubikey-manager)
(( MESHTASTIC )) && PACKAGES+=(python3-pip)
printf 'Selected packages:\n%s\n' "${PACKAGES[*]}"
echo "Firefox=$FIREFOX  YubiKey tools=$YUBIKEY  Meshtastic prerequisites=$MESHTASTIC"
if (( DRY_RUN )); then
  echo 'DRY RUN ONLY: no package or filesystem modifications.'
  exit 0
fi
export DEBIAN_FRONTEND=noninteractive
apt-get update
MISSING=()
for package in "${PACKAGES[@]}"; do
  if ! apt-cache show "$package" >/dev/null 2>&1; then MISSING+=("$package"); fi
done
if (("${#MISSING[@]}")); then
  printf 'Unavailable packages: %s\n' "${MISSING[*]}" >&2
  echo 'Install aborted. Verify DietPi Debian release and package alternatives.' >&2
  exit 1
fi
apt-get install -y --no-install-recommends "${PACKAGES[@]}"
install -d -m 0755 /opt/simplydeck
cp -a "$ROOT/simplydeck" /opt/simplydeck/
install -m 0755 "$ROOT/install/simplydeck-launch" /usr/local/bin/simplydeck-launch
echo 'Done. Start simplydeck-launch from a working Labwc graphical session.'
echo 'No login, SSH authentication, PAM or recovery settings were changed.'
