# Lumi

Reads English text from a game or app screen (OCR), translates it to Vietnamese, shows it as a subtitle and
speaks it. Every stage (capture, OCR, translate, speak) sits behind an interface, so it can run on this PC, on
another machine (see the speech server) or in the cloud. Design and decisions: start at `docs/README.md`.

## Develop (Windows)
Needs `uv` and, for the web page, Node 20+. Every command is one line: `uv run scripts/dev.py <command>`.
```
uv run scripts/dev.py setup     # .venv, Python and web dependencies (once)
uv run scripts/dev.py dev       # live: backend restarts on Python changes, the page reloads on web changes
uv run scripts/dev.py run       # run from source, no watching
uv run scripts/dev.py test      # ruff, Python tests, web typecheck and tests (--slow: real models and OCR)
uv run scripts/dev.py build     # web parts, then dist\Lumi and its zip (stops a running Lumi.exe first)
uv run scripts/dev.py build-speech   # dist\LumiSpeech and its zip
uv run scripts/dev.py build-listen   # dist\LumiListen and its zip
```
Also: `build-web`, `stop`, `components`. Details: `docs/ops/setup.md`, `docs/ops/build.md`, `docs/architecture/ui.md`.
Useful variables: `LUMI_PORT`, `LUMI_NO_BROWSER=1`, `LUMI_DATA_DIR`, `LUMI_ENGINE`.

## Speech server (speech engine on another PC)
The game PC pairs once with a 6-digit code shown in the server's terminal; the page has a "Máy chủ giọng nói"
section. Design: `docs/modules/speech-server.md`.

- **Windows server:** unzip `LumiSpeech-<version>-win64.zip`, double-click `LumiSpeech.exe`.
- **From source:** `python -X utf8 -m lumi.speech_server_cli [--profile cpu-light|cpu|gpu] [--port 8765] [--yes]`.

### Install on an Ubuntu server (x86_64 checked, ARM64 not tried; Python 3.12; no root)
Needs only `curl` and `tar`, and a normal user (not root). The install folder is a parameter: the argument, else
`LUMI_DIR`, else `./lumispeech` under the folder you run it from. Everything (uv, the Python environment with exact
versions checked by hash, the speech engine, `run.sh`, a systemd unit) goes inside that folder and nowhere else.
```
curl -fsSL https://raw.githubusercontent.com/mixnz/Lumi/master/install-speech.sh | bash -s -- /home/ubuntu/lumispeech
```
- Without the path (`... | bash`) it installs into `./lumispeech`. `LUMI_DIR=/srv/speech bash install-speech.sh` works too.
- Run the same line again to update; `data/` with the pairing and `models/` are kept. A folder that is not a Lumi
  install is never overwritten.
- The folder cannot be moved afterwards (the environment holds absolute paths); to change place, install again
  there and copy `data/` and `models/` over. For `/srv` or `/opt`: `sudo mkdir` it and `sudo chown` it to your user.
- `LUMI_REF=v0.1.0` pins a released version (default: `master`). To read the script first, download it and run
  `bash install-speech.sh <folder>`. The repository must be public for the line above to work.

Then (`<folder>` is the install folder):
```
<folder>/run.sh                                      # asks the engine; or: run.sh --profile cpu-light --yes
sudo cp <folder>/lumi-speech.service /etc/systemd/system/ && sudo systemctl enable --now lumi-speech
journalctl -u lumi-speech -f                         # pairing code and one line per request
sudo ufw allow 8765/tcp && sudo ufw allow 5353/udp   # only if ufw is on (API and mDNS discovery)
```
Details: `docs/ops/speech-server-linux.md`.

## Recognition server (hears English on another PC)
Speech recognition with faster-whisper for profiles that read audio. Best with an NVIDIA GPU; also runs on a CPU.
Pair from the profile's sound settings: "Tìm máy chủ" (or type the address), then the 6-digit code. Details: `docs/modules/recognition-server.md`.

- **Windows:** unzip `LumiListen-<version>-win64.zip`, double-click `LumiListen.exe`.
- **Ubuntu** (x86_64, no root; same rules for the folder, updating and `LUMI_REF` as above):
```
curl -fsSL https://raw.githubusercontent.com/mixnz/Lumi/master/install-listen.sh | bash -s -- /home/ubuntu/lumilisten
<folder>/run-listen.sh                               # asks the model; or: run-listen.sh --yes
sudo cp <folder>/lumi-listen.service /etc/systemd/system/ && sudo systemctl enable --now lumi-listen
sudo ufw allow 8766/tcp && sudo ufw allow 5353/udp   # only if ufw is on (API and mDNS discovery)
```

## License
Apache License 2.0, see `LICENSE`.
