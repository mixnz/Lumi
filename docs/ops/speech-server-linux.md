# Speech server on Linux (Ubuntu)

Status: implemented and checked on Ubuntu 24.04 x86_64 (run from source, no root needed to install).
The systemd service file is generated but was not started (that needs sudo). Design: `modules/speech-server.md`.

## Install
Copy `src/`, `pyproject.toml` and `deploy/` into one folder on the server, then `bash deploy/linux/install.sh`.
Everything stays inside that folder: `.tools/` (uv), `.venv/`, `.cache/`, later `models/` and `data/`; a system
Python 3.12 is used, else uv fetches one into `.python/`. Needs `curl` and internet. About 700 MB before the
model, 400 MB more for the CPU-light model. The script installs the extra `speech-server` of `pyproject.toml`
and `vieneu==3.9.0` with `--no-deps` (it would pull `gradio`), then writes `run.sh` and `lumi-speech.service`.

## Run
- By hand: `./run.sh` (asks which engine) or `./run.sh --profile cpu-light --yes`. The terminal shows the engine
  state, the addresses, the pairing code and one line per request; Enter clears and shows the block again.
  Data (`data/speech_server.json`, hashed tokens) and models live beside `run.sh`.
- At boot: `sudo cp lumi-speech.service /etc/systemd/system/ && sudo systemctl enable --now lumi-speech`,
  then `journalctl -u lumi-speech -f` for the code and the requests (with no keyboard the Enter watcher just ends).
- Firewall: `ufw allow 8765/tcp` (API) and `ufw allow 5353/udp` (mDNS answers).

## Update
Replace `src/` and `pyproject.toml` with the new ones and run `install.sh` again (it reuses uv and the venv);
`data/` and `models/` stay, so paired game PCs stay paired. Restart the service.

## Checked on the machine
Server started with `--profile cpu-light --yes`, found the host's LAN and VPN addresses, was found by name by a
Windows game PC through mDNS and paired. Speed on the test server (a small x86_64 mini PC): about 1.0 s for a 1.1 s
line and 1.7 s for a 2.4 s line, so a long run of lines falls behind real time; the game PC's speed-up rule
and its queue absorb some of it.

## Not done
- A Linux binary (PyInstaller): `components.json` lists Windows wheels, so a Linux binary would have to bundle the
  speech runtime instead of downloading it. Source install does the job, so this waits for a real need.
- ARM64 is expected to work (all wheels exist) but was not tried.
