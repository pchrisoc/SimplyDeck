# Installation, verification and recovery

## DietPi
Flash the **official Raspberry Pi ARM64 DietPi image**, boot the Pi 4 and complete first-boot setup. Maintain a known-working local console and SSH recovery route. Create a storage backup before changing any login or boot settings.

```sh
sudo apt update && sudo apt install -y git
git clone https://github.com/pchrisoc/SimplyDeck.git
cd SimplyDeck
sudo bash install/install.sh --dry-run
sudo bash install/install.sh --apply
```

The script verifies architecture and package names before installing. Distro-specific packages can differ; if any are unavailable, it stops without performing an installation. Finish configuring a graphical Linux seat/session per DietPi version. Once Labwc runs, launch as your **normal user**, not root:

```sh
simplydeck-launch
```

Add `simplydeck-launch` to `~/.config/labwc/autostart` only after a successful manual test. If Labwc is unavailable on your image, use a supported Xorg/Openbox setup as a fallback; the Qt Widgets app does not rely on Chromium.

## Optional browser

```sh
sudo bash install/install.sh --apply --with-firefox
```

Firefox ESR is opt-in. No Chromium, Electron, Google services or Qt WebEngine is installed by the installer.

## Optional YubiKey

The YubiKey is **not required** for local login, first boot or normal operation. The opt-in flag only installs FIDO2 tools; it does **not** change `sshd_config`, PAM, passwords, key policies or authorized keys.

```sh
sudo bash install/install.sh --apply --with-yubikey
ssh -V
ssh-keygen -t ed25519-sk -O verify-required -f "$HOME/.ssh/id_simplydeck_sk"
```

Run `ssh-keygen` interactively **as the normal user on the device with the key attached**. `verify-required` requests PIN/user verification. Older security keys might support `ecdsa-sk` but not `ed25519-sk`. Add only the **.pub** public key to your target SSH server's `authorized_keys` or GitHub SSH key settings. Test in an independent SSH session before even considering changing the existing login configuration. Keep a separately tested recovery login and preferably enroll your second physical YubiKey as a distinct credential. Never upload any credential, key handle, FIDO2 export, recovery code, PIN or serial number. Git commit signing can be configured separately if desired.

Official guidance: https://developers.yubico.com/SSH/Securing_SSH_with_FIDO2.html

## Optional mesh radio

```sh
sudo bash install/install.sh --apply --with-meshtastic
```

This installs Python packaging tools, **not** Meshtastic firmware, credentials or a tested Python binding. Select the exact supported radio, confirm serial device permissions, then install a tested Meshtastic version in a dedicated venv.

## Test and rollback

```sh
python3 -m unittest discover -s tests -v
python3 -m compileall -q simplydeck
python3 -m simplydeck.health
command -v labwc
command -v simplydeck-launch
```

Remove your Labwc autostart entry to stop GUI autostart. The installer does not change authentication or networking. To fully recover OS state, restore the verified image backup. This release is a **functional early scaffold**, not a fully tested hardware appliance.
