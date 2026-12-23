# Lumi

Reads English text from a game or app screen (OCR), translates it to Vietnamese, shows it as a subtitle and
speaks it. Every stage (capture, OCR, translate, speak) sits behind an interface, so it can run on this PC, on
another machine (see the speech server) or in the cloud. Design and decisions: start at `docs/README.md`.

## Develop (Windows)
```
uv venv --python 3.12 .venv
uv pip install --python .venv\Scripts\python.exe -e ".[dev,speed,capture,ocr-windows,ocr-rapidocr,build]"
uv pip install --python .venv\Scripts\python.exe vieneu
```
Details, the GPU engine and the OCR model: `docs/ops/setup.md`.

## Run
```
.venv\Scripts\python.exe -X utf8 -m lumi
```
The terminal prints the address (port 18765, or the next free one) and opens the page.
Useful variables: `LUMI_PORT`, `LUMI_NO_BROWSER=1`, `LUMI_DATA_DIR`, `LUMI_ENGINE`.

## Test
```
.venv\Scripts\python.exe -X utf8 -m pytest -q          # fast, no model
.venv\Scripts\python.exe -X utf8 -m pytest -m slow     # loads the real speech model, runs real OCR and capture
```

## Build the Windows packages
```
taskkill /F /IM Lumi.exe                                # a running Lumi.exe blocks the build
.venv\Scripts\python.exe -X utf8 packaging/build.py     # dist\Lumi\ and dist\Lumi-<version>-win64.zip
.venv\Scripts\python.exe -X utf8 packaging/build.py speech   # dist\LumiSpeech\ and its zip
```
The optional downloads are pinned in `src/lumi/components.json`; `packaging/components.py` regenerates it only when you
upgrade a dependency on purpose (see `docs/ops/build.md`). More: `docs/ops/build.md`.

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
curl -fsSL https://raw.githubusercontent.com/mixnz/Lumi/master/install.sh | bash -s -- /home/ubuntu/lumispeech
```
- Without the path (`... | bash`) it installs into `./lumispeech`. `LUMI_DIR=/srv/speech bash install.sh` works too.
- Run the same line again to update; `data/` with the pairing and `models/` are kept. A folder that is not a Lumi
  install is never overwritten.
- The folder cannot be moved afterwards (the environment holds absolute paths); to change place, install again
  there and copy `data/` and `models/` over. For `/srv` or `/opt`: `sudo mkdir` it and `sudo chown` it to your user.
- `LUMI_REF=v0.1.0` pins a released version (default: `master`). To read the script first, download it and run
  `bash install.sh <folder>`. The repository must be public for the line above to work.

Then (`<folder>` is the install folder):
```
<folder>/run.sh                                      # asks the engine; or: run.sh --profile cpu-light --yes
sudo cp <folder>/lumi-speech.service /etc/systemd/system/ && sudo systemctl enable --now lumi-speech
journalctl -u lumi-speech -f                         # pairing code and one line per request
sudo ufw allow 8765/tcp && sudo ufw allow 5353/udp   # only if ufw is on (API and mDNS discovery)
```
Details: `docs/ops/speech-server-linux.md`.

## License
Apache License 2.0, see `LICENSE`.
