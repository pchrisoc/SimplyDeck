#!/usr/bin/env bash
# Privileged package/release backend. User-facing menu: install/simplydeck.sh.
set -Eeuo pipefail
DRY=1; ROLLBACK=0; REMOVE=0; PROFILES=(base)
for arg in "$@"; do
  case "$arg" in
    --apply) DRY=0;;
    --dry-run) DRY=1;;
    --rollback) ROLLBACK=1;;
    --deselect-only) REMOVE=1;;
    --profile=*) PROFILES+=("${arg#*=}");;
    --with-firefox) PROFILES+=(browser);;
    --with-yubikey) PROFILES+=(security);;
    --with-meshtastic) PROFILES+=(radio);;
    --help|-h) echo 'Usage: install.sh [--apply|--dry-run] [--profile=MODULE] [--rollback|--deselect-only]'; exit 0;;
    *) echo "Unknown option: $arg" >&2; exit 2;;
  esac
done
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PREFIX=/opt/simplydeck
case "$(dpkg --print-architecture)" in arm64|amd64) ;; *) echo "Unsupported Debian architecture" >&2; exit 1;; esac
grep -Eqi 'debian|dietpi|raspbian' /etc/os-release || { echo "Debian-compatible OS required"; exit 1; }
resolved="$(python3 -I "$ROOT/install/catalog.py" resolve "${PROFILES[@]}")"
mapfile -t PROFILES <<<"$resolved"
package_text="$(python3 -I "$ROOT/install/catalog.py" packages "${PROFILES[@]}")"
mapfile -t PACKAGES <<<"$package_text"
DESKTOP=0
[[ " ${PROFILES[*]} " != *" desktop "* ]] || DESKTOP=1
printf 'Profiles: %s\nPackages: %s\n' "${PROFILES[*]}" "${PACKAGES[*]}"
if (( DRY )); then
  if (( DESKTOP )); then echo "Qt binding: PySide6 Widgets preferred, PyQt6 fallback (resolved after apt update)."; fi
  echo "Dry run; rollback=$ROLLBACK deselect=$REMOVE. No modifications."; exit 0
fi
(( EUID == 0 )) || { echo 'Run --apply via sudo (or use the normal-user setup menu).' >&2; exit 1; }
python3 -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
install -d -m 0755 "$PREFIX/releases"
exec 9>"$PREFIX/install.lock"
flock -x 9
valid_release() {
  local real
  real="$(realpath -e -- "$1")" || return 1
  [[ "$real" == "$PREFIX/releases/"* && -d "$real/simplydeck" && -f "$real/profiles" ]]
}
switch() { valid_release "$1"; ln -s "$1" "$PREFIX/.link.$$"; mv -Tf "$PREFIX/.link.$$" "$PREFIX/$2"; }
if [[ -f "$PREFIX/rollback-pointers" ]]; then echo "Interrupted rollback journal at $PREFIX/rollback-pointers; inspect current/previous links before proceeding." >&2; exit 1; fi
if (( ROLLBACK )); then
  [[ -L "$PREFIX/previous" && -L "$PREFIX/current" ]] || { echo 'No previous release'; exit 1; }
  old="$(readlink "$PREFIX/current")"; prev="$(readlink "$PREFIX/previous")"
  valid_release "$old"; valid_release "$prev"
  # Journal both pointers before changing them; restore manually if power is lost between moves.
  printf '%s\n%s\n' "$old" "$prev" > "$PREFIX/rollback-pointers"
  switch "$prev" current; switch "$old" previous
  rm -f "$PREFIX/rollback-pointers"
  echo 'Application release rolled back; OS packages unchanged.'; exit 0
fi
if (( REMOVE )); then
  [[ -L "$PREFIX/current" ]] || { echo 'No installed release to deselect modules from'; exit 1; }
  valid_release "$(readlink "$PREFIX/current")"
  mapfile -t old_profiles < "$PREFIX/current/profiles"
  old_resolved="$(python3 -I "$ROOT/install/catalog.py" resolve "${old_profiles[@]}")"
  for profile in "${PROFILES[@]}"; do
    grep -Fxq "$profile" <<<"$old_resolved" || { echo "Cannot add $profile during deselection"; exit 1; }
  done
else
  apt-get -o Acquire::Retries=3 update
  if (( DESKTOP )); then
    if apt-cache show python3-pyside6.qtwidgets >/dev/null 2>&1; then PACKAGES+=(python3-pyside6.qtwidgets python3-pyside6.qtcore)
    else PACKAGES+=(python3-pyqt6); fi
  fi
  for package in "${PACKAGES[@]}"; do apt-cache show "$package" >/dev/null 2>&1 || { echo "Unavailable: $package"; exit 1; }; done
  plan="$(apt-get -s --no-install-recommends install "${PACKAGES[@]}")"
  if grep -Eiq '^Inst (chromium[^ ]*|electron[^ ]*|[^ ]*qt[56]?webengine[^ ]*|google-chrome[^ ]*) ' <<<"$plan"; then
    echo 'Refusing Chromium/Electron/QtWebEngine dependency; choose another profile.' >&2; exit 1
  fi
  if grep -q '^Remv ' <<<"$plan"; then echo 'Refusing package plan with removals.' >&2; exit 1; fi
  apt-get -o Acquire::Retries=3 install -y --no-install-recommends --no-remove "${PACKAGES[@]}"
fi
release="$(mktemp -d "$PREFIX/releases/release.XXXXXXXX")"
trap 'if [[ -n ${release:-} && $(readlink "$PREFIX/current" 2>/dev/null || true) != "$release" ]]; then rm -rf -- "$release"; fi' EXIT
chmod 0755 "$release"
if (( REMOVE )); then
  cp -a "$PREFIX/current/simplydeck" "$release/"
else
  cp -a "$ROOT/simplydeck" "$release/"
fi
cp -a "$ROOT/install" "$ROOT/config" "$release/"
# The installed application is system-owned, even when source checkout belongs to a normal user.
if [[ -n $(find "$release" -type l -print -quit) ]]; then echo 'Refusing symbolic links in application release.' >&2; exit 1; fi
chown -R root:root "$release"
chmod -R go-w "$release"
printf '%s\n' "${PROFILES[@]}" > "$release/profiles"
(cd "$release"; python3 -m compileall -q simplydeck; python3 -m simplydeck.health >/dev/null; if [[ -f simplydeck/cli.py ]]; then python3 -m simplydeck.cli --list >/dev/null; fi)
if (( DESKTOP )); then
  python3 -c 'import importlib.util as i; assert i.find_spec("PySide6") or i.find_spec("PyQt6")'
  smoke_dir="$(mktemp -d)"
  if ! (cd "$release"; HOME="$smoke_dir" XDG_CONFIG_HOME="$smoke_dir/config" XDG_STATE_HOME="$smoke_dir/state" XDG_RUNTIME_DIR="$smoke_dir" QT_QPA_PLATFORM=offscreen timeout 20 python3 -m simplydeck --smoke-test); then
    rm -rf -- "$smoke_dir"; echo 'Qt smoke test failed; previous application release retained.' >&2; exit 1
  fi
  rm -rf -- "$smoke_dir"
fi
# Install stable wrappers before pointer switch; keep old wrappers compatible.
# Preserve unrelated executables, including existing sd (a common utility).
cli=/usr/local/bin/simplydeck
alias=/usr/local/bin/sd
if [[ -e "$cli" || -L "$cli" ]]; then
  if [[ -L "$cli" || ! -f "$cli" ]] || ! grep -Fq '# Stable CLI entry point. Also used by the conflict-safe sd alias.' "$cli"; then
    echo "Existing unrelated $cli; refusing to overwrite." >&2; exit 1
  fi
fi
install -m 0755 "$ROOT/install/simplydeck" "$cli"
if [[ -e "$alias" || -L "$alias" ]]; then
  if [[ ! -L "$alias" || "$(readlink "$alias")" != simplydeck ]]; then
    echo "Existing unrelated $alias; leaving it untouched. Use simplydeck instead." >&2
  fi
elif command -v sd >/dev/null 2>&1; then
  echo 'An existing sd is on PATH; not shadowing it. Use simplydeck instead.' >&2
else
  ln -s simplydeck "$alias"
fi
for executable in simplydeck-launch simplydeck-config simplydeck-runtime simplydeck-setup; do
  install -m 0755 "$ROOT/install/$executable" "/usr/local/bin/$executable"
done
if [[ -L "$PREFIX/current" ]]; then switch "$(readlink "$PREFIX/current")" previous; fi
switch "$release" current
release=''
echo 'Installed. No login, network, boot or YubiKey policies changed.'
