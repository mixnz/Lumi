# Speech server on Linux (Ubuntu)

Status: implemented and checked on Ubuntu 24.04 x86_64 (run from source, no root needed to install; the download
step was checked with a local archive, not yet with the GitHub URL, which needs the repository to be public).
The systemd service file is generated but was not started (that needs sudo). Design: `modules/speech-server.md`.

## Install
`curl -fsSL https://raw.githubusercontent.com/mixnz/Lumi/master/install-speech.sh | bash` (`install-speech.sh` in the project root; add `-s -- <folder>` after `bash` to choose the folder). It refuses to run as root.
It downloads the project archive from GitHub with curl and tar (no git), copies `src/`, `deploy/` and `pyproject.toml`
into the install folder (argument, else `LUMI_DIR`, else `./lumispeech`; `LUMI_REF` picks a branch or tag) and runs `deploy/linux/install.sh`. That script
keeps everything inside the folder: `.tools/` (uv), `.venv/`, `.cache/`, later `models/` and `data/`; a system
Python 3.12 is used, else uv fetches one into `.python/`. About 700 MB of libraries, 400 MB more for the CPU-light
model. Libraries come from `deploy/linux/requirements.txt` (a universal lock with hashes, so x86_64 and ARM64 both
resolve; made from `requirements.in` with `uv pip compile --universal --python-version 3.12 --generate-hashes`) and
`vieneu==3.9.0` from `requirements-vieneu.txt` without dependencies (it would pull `gradio`). Then `run.sh` and
`lumi-speech.service` are written (git-ignored). Change a dependency: edit `requirements.in`, recompile, then run
`python packaging/components.py` so the Windows manifest follows (`docs/ops/build.md`), commit both.

## Run
- By hand: `./run.sh` (asks which engine) or `./run.sh --profile cpu-light --yes`. The terminal shows the engine
  state, the addresses, the pairing code and one line per request; Enter clears and shows the block again.
  Data (`data/speech_server.json`, hashed tokens) and models live beside `run.sh`.
- At boot: `sudo cp lumi-speech.service /etc/systemd/system/ && sudo systemctl enable --now lumi-speech`,
  then `journalctl -u lumi-speech -f` for the code and the requests (with no keyboard the Enter watcher just ends).
- Firewall: `ufw allow 8765/tcp` (API) and `ufw allow 5353/udp` (mDNS answers).

## Update
Run the same line again with the same folder: it replaces `src/` and `deploy/` with the new ones and reinstalls. `data/` and `models/`
stay, so paired game PCs stay paired. Restart the service. A folder that is not a Lumi install is never overwritten.
The install folder cannot be moved: the venv, `run.sh` and the unit hold absolute paths. To change place, install
again there and copy `data/` and `models/`.

## Checked on the machine
Server started with `--profile cpu-light --yes`, found the host's LAN and VPN addresses, was found by name by a
Windows game PC through mDNS and paired. Speed on the test server (a small x86_64 mini PC): about 1.0 s for a 1.1 s
line and 1.7 s for a 2.4 s line, so a long run of lines falls behind real time; the game PC's speed-up rule
and its queue absorb some of it.

## Not done
- A Linux binary (PyInstaller): `components.json` lists Windows wheels, so a Linux binary would have to bundle the
  speech runtime instead of downloading it. Source install does the job, so this waits for a real need.
- ARM64 is expected to work (all wheels exist) but was not tried.
