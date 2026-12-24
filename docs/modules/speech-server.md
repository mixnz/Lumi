# Speech server

Status: design approved 2026-12-23. Phases 1-3 implemented (server, client, pairing, mDNS discovery, settings page,
Windows package); not built: Linux binary, periodic health check, phase 4. Code: `speech/remote/speech_server.py`, `speech_server_cli.py`,
`speech/remote/speech_pairing.py`, `speech/remote/speech_wav.py`, `speech/remote/speech_discovery.py`, `speech/remote/remote_speech.py`, `api.py` (`/api/speech-server*`, engine `remote`),
`web/speech_server.js`, `packaging/build.py speech`.

Runs the TTS engine on another machine (weak, no GPU, maybe Ubuntu later); the game PC speaks with it
over the LAN. The server is a separate terminal program; the game PC only holds a client.

## Shape
- Server: `lumi.speech.remote.speech_server`, a console program with no web page, OCR or capture. Built as its own
  small package (`LumiSpeech`, console window; double-click on Windows opens the terminal). It reuses
  `lumi.speech` (`VieneuSynthesizer`, model pins) and the component download for the speech engine.
- Client: `RemoteSynthesizer` implements `Synthesizer` (`speech/speech_queue.py`). Playback, ducking and the
  speed rule stay on the game PC, so the rest of the pipeline does not change.
- Profiles: `cpu-light` (default, the planned machine is weak), `cpu`, `gpu`. Chosen by a terminal menu
  at start, or by flags for unattended runs: `--profile cpu-light --port 8765 --yes`.
- Model download: the server asks before downloading, never on the game PC.

## API (HTTP, JSON; audio is WAV 16-bit mono)
| Route | Auth | Purpose |
|-------|------|---------|
| `GET /info` | none | name, version, profile, sample_rate, state `loading\|ready\|failed` |
| `POST /pair {code}` | code | returns a long random token; the code is single-use |
| `GET /voices` | token | `[{label, key}]` |
| `POST /synthesize {text, voice}` | token | WAV bytes; 400 unknown voice, 503 not ready |
One lock around the engine: several clients queue. Client timeout ~10 s per line.

## Pairing
The server prints a 6-digit code at start (new after each successful pairing). The user types it in the
game PC's page once; the client stores the token in `data/` and sends it as `Authorization: Bearer`.
Five wrong codes lock pairing for 60 s. Tokens are kept hashed on the server (`speech-server.json`).
Plain HTTP: the traffic is dialogue lines on the home network.

## Discovery
mDNS / DNS-SD (`zeroconf`), service `_lumi-speech._tcp.local.`, TXT: name, profile. The server announces
itself at start (`ZeroconfAnnouncer`; failing to announce only logs a warning). The page's "Tìm máy chủ"
(`GET /api/speech-server/discover`) browses for ~3 s on demand; of a server's addresses a LAN one is
preferred over VPN/link-local. Typing `host:port` is the fallback when multicast is blocked (guest Wi-Fi,
VLAN, firewall). The server's state is read from `/info` (`GET /api/speech-server/status`), not from mDNS.
Discovery sits behind a `Discovery` interface so tests use a fake.

## Game PC behaviour
- Settings pick the voice source: this PC, or a paired server. Voices come from the server.
- The remote source never loads a local model. If a local engine is already loaded (the user loaded it
  earlier) and the server fails, lines go to it; its voice is the same name if it exists, else its first.
  If none is loaded the line is skipped (`on_skipped`) and the queue goes on.
- A server that failed is left alone for 15 s (lines go to the fallback or are skipped without waiting for another
  timeout), then tried again. The page shows the paired server's state (button "Kiểm tra"); there is no periodic health check.
- `SpeechQueue` reads `sample_rate` right after each line is made, so a line from the fallback engine plays at its own rate.
- Engine name `remote` (`POST /api/engine`) connects to the paired server (needs no model); it is remembered like a local engine.
- Routes on the game PC (local only): `GET /api/speech-server` `{paired, name, url, active}`, `POST /api/speech-server/pair`
  `{address, code}` (400 with the server's reason), `DELETE /api/speech-server`. The token stays in `data/speech_remote.json`.
- Server terminal: shows the info block (engine state, addresses, pairing code) at start and again when the engine
  finishes loading or a pairing changes the code, so model-download output cannot bury it; one line per request
  (time, seconds of audio, time taken, shortened text; refused pairings); Enter clears the window and shows the
  block again. Only warnings are logged.
- Run the server: `python -X utf8 -m lumi.speech_server_cli [--profile cpu-light|cpu|gpu] [--port 8765] [--yes]`;
  checked by hand on this PC (CPU-light: 0.45 s for a 1 s line, 0.7 s for a 3 s line, over HTTP).

## Page
Settings > "Máy chủ giọng nói (máy khác)": "Tìm máy chủ" (picking one fills the address), address and code
fields, "Ghép cặp"; when paired: name, address, state badge, "Kiểm tra", "Bỏ ghép cặp". The voice list has
the entry "Máy chủ giọng nói (máy khác)" (engine `remote`). Names from the network are shown as text only.

## Build and platforms
`python packaging/build.py speech` -> `dist/LumiSpeech/` + zip (~39 MiB): a console program without the
speech runtime. On first start it asks, then downloads the `speech-cpu` component (the same one the game PC
offers) and the model; `--yes` skips the questions. The GPU engine is not in this package (the menu says so).
Checked: the built exe downloaded both, loaded CPU-light, was found by name, paired and spoke over the LAN.
Ubuntu: run from source with `deploy/linux/install.sh` (`ops/speech-server-linux.md`, checked on x86_64). No Linux
binary: `components.json` is Windows-only, so one would have to bundle the runtime.

## Tests
`tests/test_speech_server.py` (WAV, pairing and lock-out, server routes, client, address parsing, fallback rules, terminal
menu), `tests/test_api_speech_server.py` (pairing and engine `remote` in the app, per-line sample rate). Discovery and the packaged-runtime download: fakes (`test_speech_server.py`); `/discover` and `/status` in `test_api_speech_server.py`.

## Phases
1-3 done: server, client, manual address, pairing; mDNS discovery; page, packaging, firewall notes.
4. Optional: translate and OCR behind the same server.
