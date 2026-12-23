#!/usr/bin/env bash
# Installs the Lumi speech server on Linux, entirely inside the project folder (nothing else is touched):
#   .tools/ (uv)  .python/ (Python, only when the system has no 3.12)  .venv/  .cache/  data/  models/
# Run it from anywhere:  bash deploy/linux/install.sh
# Afterwards:  ./run.sh   (asks which engine) or  ./run.sh --profile cpu-light --yes
# and, to start it at boot, the sudo commands this script prints for lumi-speech.service.
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

export UV_CACHE_DIR="$ROOT/.cache/uv"
export UV_PYTHON_INSTALL_DIR="$ROOT/.python"
UV="$ROOT/.tools/uv"

if [ ! -x "$UV" ]; then
  command -v curl >/dev/null || { echo "curl is needed to download uv (sudo apt install curl)."; exit 1; }
  echo "Downloading uv into $ROOT/.tools ..."
  curl -LsSf https://astral.sh/uv/install.sh | env UV_UNMANAGED_INSTALL="$ROOT/.tools" sh
fi

[ -x "$ROOT/.venv/bin/python" ] || "$UV" venv --python 3.12 "$ROOT/.venv"
echo "Installing the speech server ..."
PY="$ROOT/.venv/bin/python"
# Exact, checked versions (deploy/linux/requirements.txt); vieneu asks for gradio, a web demo nobody needs here,
# so it goes in alone, without its dependencies.
"$UV" pip install --python "$PY" --require-hashes -r "$ROOT/deploy/linux/requirements.txt"
"$UV" pip install --python "$PY" --require-hashes --no-deps -r "$ROOT/deploy/linux/requirements-vieneu.txt"
"$UV" pip install --python "$PY" --no-deps -e "$ROOT"

cat > "$ROOT/run.sh" <<EOF
#!/usr/bin/env bash
# Starts the Lumi speech server. Options: --profile cpu-light|cpu  --port 8765  --name NAME  --yes
export LUMI_DATA_DIR="$ROOT/data"
export HF_HOME="$ROOT/models"
cd "$ROOT"
exec "$ROOT/.venv/bin/python" -X utf8 -m lumi.speech_server_cli "\$@"
EOF
chmod +x "$ROOT/run.sh"

cat > "$ROOT/lumi-speech.service" <<EOF
[Unit]
Description=Lumi speech server
After=network-online.target
Wants=network-online.target

[Service]
User=$(id -un)
WorkingDirectory=$ROOT
ExecStart=$ROOT/run.sh --profile cpu-light --yes
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

echo
echo "Done. Try it:   $ROOT/run.sh"
echo "To start it at boot (needs sudo; the service file is in this folder):"
echo "  sudo cp $ROOT/lumi-speech.service /etc/systemd/system/ && sudo systemctl enable --now lumi-speech"
echo "  journalctl -u lumi-speech -f      (the pairing code and the requests are shown there)"
echo "If ufw is on:  sudo ufw allow 8765/tcp && sudo ufw allow 5353/udp"
