# Recognition server

Status: implemented 2026-12-25 (checked with recorded speech; live use still to be tried).

Speech is recognized with faster-whisper on a machine with an NVIDIA GPU, so the game PC spends
almost no CPU on it. It is the fourth choice of recognizer (`audio-input.md`), next to the local ones.

## Shape
- Server: `lumi.listen_server_cli` (`listen/server.py`), a terminal program. Flags:
  `--model small.en|base.en|turbo` (asked when missing; revisions pinned), `--device auto|cuda|cpu` (auto: the
  GPU when there is one), `--host`, `--port` (8766), `--name`, `--yes` (never ask: the default model, download
  when needed). Default model: `small.en` on a GPU, `base.en` on the CPU.
- Client: `RemoteRecognizer` (`listen/remote.py`) is a `SpeechRecognizer`. Voice detection and the
  sentence rules stay on the game PC (component `listen`), so audio is sent only around speech.
- Pairing works like the speech server's (`speech-server.md`): a 6-digit code, then a bearer token.
  The game PC keeps it in `data/listen_remote.json`, the server keeps hashes in `data/listen_server.json`.
  The server announces `_lumi-listen._tcp.local.` (mDNS, same code as the speech server's), so the page can
  find it on the same network; across a VPN the address is typed.
- Plain HTTP: the captured speech crosses the network unencrypted, so use a home network or a VPN.

## API
| Route | Auth | Purpose |
|---|---|---|
| `GET /info` | none | name, version, model, state `loading\|ready\|failed`, error |
| `POST /pair {code}` | code | returns a token |
| `POST /recognize` | token | body: 16 kHz mono int16 LE, at most 30 s; returns `{words:[{text,start,end}]}` |

The whole growing buffer is sent each time (10 s = 320 KB). A request has a 5 s timeout; a failure
shows in the header and the next audio is tried again.

## Game PC routes (local only)
`GET /api/listen-server` `{paired,name,url}`, `GET /api/listen-server/discover`, `POST /api/listen-server/pair {address,code}`,
`GET /api/listen-server/status`, `DELETE /api/listen-server`. The page shows these under the
recognizer choice.

## Install
**Windows** (`LumiListen`, built by `uv run scripts/dev.py build-listen`): unzip, double-click
`LumiListen.exe`. It asks before each download: the recognition runtime (component `listen-server`, ~60 MB),
the CUDA library cuBLAS when there is an NVIDIA GPU (`listen-cuda`, ~600 MB; refused = runs on the CPU), and
the model. Both components are marked `server` in `components.json`, so the app does not offer them.

**Linux** (x86_64, Python 3.12 or downloaded by uv, no root; for a GPU the NVIDIA driver is there already):
`curl -fsSL https://raw.githubusercontent.com/mixnz/Lumi/master/install-listen.sh | bash -s -- <folder>`
(without a folder: `./lumilisten`). About 2.6 GB with the CUDA libraries, plus the model. It runs
`deploy/linux/install-listen.sh`, which writes `run-listen.sh` and `lumi-listen.service` (starts with `--yes`).
Run the same line again to update; `data/` and `models/` stay. Versions are locked in
`deploy/linux/requirements-listen.txt`. Starting at boot needs the sudo commands the script prints.
Firewall: allow 8766/tcp and, for the search, 5353/udp.

## Measured (2026-12-25, GTX 1050 Mobile 2 GB, `int8_float32`, clean speech)
| Model | One decode, 2-10 s of audio | GPU memory |
|---|---|---|
| base.en | 0.14-0.24 s | 205 MB |
| small.en | 0.40-0.69 s | 397 MB |
| turbo | 1.5-1.7 s | 941 MB |

Through the listening loop over a VPN with `small.en`: first words after 1.0 s, finished lines about
as soon as Parakeet's, game PC CPU near zero. Not tried: long runs (laptop heat), noisy audio.

## Tests
`tests/test_listen_server.py` (routes, client, audio limits, loader), `tests/test_api_listen.py`
(pairing routes), `tests/test_listen_source.py` (reload after pairing), `ListenServerCard.test.tsx`.
