#!/usr/bin/env bash
# Lumi recognition server (hears English): one-file installer and updater for Linux (Ubuntu). Needs only curl and tar.
#   curl -fsSL https://raw.githubusercontent.com/mixnz/Lumi/master/install-listen.sh | bash -s -- /path/to/folder
# or save it and run:  bash install-listen.sh /path/to/folder
# Install folder: the argument, else $LUMI_DIR, else ./lumilisten (under the folder you run it from).
# Everything goes inside that folder: uv, the Python environment (exact versions, checked by hash), faster-whisper
# with the CUDA libraries, run-listen.sh and a systemd unit. No root needed; an NVIDIA driver is used if there is one.
# Run it again with the same folder to update; the pairing (data/) and the models (models/) are kept.
# The folder cannot be moved afterwards (the environment holds absolute paths): install again where you want it.
# Other variables: LUMI_REF (branch or tag, default master; a tag such as v0.1.0 pins a version),
#                  LUMI_TARBALL (a different archive URL, mostly for tests).
INSTALLER=install-listen.sh
DEFAULT_DIR=lumilisten
# --- the same in every install-*.sh (each is fetched alone with curl, so it cannot source another file) ---
set -euo pipefail

REF="${LUMI_REF:-master}"
URL="${LUMI_TARBALL:-https://codeload.github.com/mixnz/Lumi/tar.gz/$REF}"
DIR="${1:-${LUMI_DIR:-$PWD/$DEFAULT_DIR}}"

if [ "$(id -u)" -eq 0 ]; then
  echo "Do not run this as root. Use a normal user (for /srv or /opt: sudo mkdir the folder, sudo chown it to that user)."
  exit 1
fi

for tool in curl tar; do
  command -v "$tool" >/dev/null || { echo "$tool is needed first: sudo apt install curl tar"; exit 1; }
done

if [ -e "$DIR" ] && [ -n "$(ls -A "$DIR")" ] && [ ! -f "$DIR/.lumi-install" ] && [ ! -f "$DIR/deploy/linux/install.sh" ]; then
  echo "$DIR exists and is not a Lumi install. Move it away or set LUMI_DIR to another folder."
  exit 1
fi
mkdir -p "$DIR"
DIR="$(cd "$DIR" && pwd)"
echo "Install folder: $DIR"

TMP="$DIR/.download"
trap 'rm -rf "$TMP"' EXIT
rm -rf "$TMP"
mkdir -p "$TMP"
echo "Downloading Lumi ($REF) ..."
curl -fSL --retry 3 "$URL" | tar -xz -C "$TMP" || { echo "Could not download $URL"; exit 1; }
SRC="$(find "$TMP" -mindepth 1 -maxdepth 1 -type d | head -1)"
[ -f "$SRC/deploy/linux/install.sh" ] || { echo "The download is not a Lumi project."; exit 1; }

# Replace the program files; .venv, data, models and the rest of the install stay.
rm -rf "$DIR/src" "$DIR/deploy"
cp -r "$SRC/src" "$SRC/deploy" "$SRC/pyproject.toml" "$DIR/"
[ ! -f "$SRC/LICENSE" ] || cp "$SRC/LICENSE" "$DIR/"
echo "$REF" > "$DIR/.lumi-install"

rm -rf "$TMP"  # exec below skips the trap
exec bash "$DIR/deploy/linux/$INSTALLER"
