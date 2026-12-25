#!/usr/bin/env bash
# Installs the Lumi recognition server (faster-whisper, on an NVIDIA GPU when there is one) on Linux x86_64, inside the project folder:
#   .tools/ (uv)  .venv-listen/  .cache/  data/  models/
# The NVIDIA driver must be installed already; the CUDA libraries come with the Python packages.
#   bash deploy/linux/install-listen.sh      then: ./run-listen.sh  (asks which model)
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

PY="$ROOT/.venv-listen/bin/python"
[ -x "$PY" ] || "$UV" venv --python 3.12 "$ROOT/.venv-listen"
echo "Installing the recognition server (about 2.5 GB with the CUDA libraries) ..."
"$UV" pip install --python "$PY" --require-hashes -r "$ROOT/deploy/linux/requirements-listen.txt"
"$UV" pip install --python "$PY" --no-deps -e "$ROOT"

cat > "$ROOT/run-listen.sh" <<EOF
#!/usr/bin/env bash
# Starts the Lumi recognition server. Options: --model small.en|base.en|turbo  --device auto|cuda|cpu
# --host ADDRESS  --port 8766  --yes
export LUMI_DATA_DIR="$ROOT/data"
export HF_HOME="$ROOT/models"
NVIDIA="\$(echo "$ROOT"/.venv-listen/lib/python3*/site-packages/nvidia)"
export LD_LIBRARY_PATH="\$NVIDIA/cublas/lib:\$NVIDIA/cudnn/lib\${LD_LIBRARY_PATH:+:\$LD_LIBRARY_PATH}"
cd "$ROOT"
exec "$PY" -X utf8 -m lumi.listen_server_cli "\$@"
EOF
chmod +x "$ROOT/run-listen.sh"

cat > "$ROOT/lumi-listen.service" <<EOF
[Unit]
Description=Lumi recognition server
After=network-online.target
Wants=network-online.target

[Service]
User=$(id -un)
WorkingDirectory=$ROOT
ExecStart=$ROOT/run-listen.sh --yes
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

echo
echo "Done. Start it:  $ROOT/run-listen.sh"
echo "The service runs the default model; add --model NAME to its ExecStart line to change it."
echo "To start it at boot (needs sudo):"
echo "  sudo cp $ROOT/lumi-listen.service /etc/systemd/system/ && sudo systemctl enable --now lumi-listen"
echo "If ufw is on:  sudo ufw allow 8766/tcp && sudo ufw allow 5353/udp"
