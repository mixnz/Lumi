# Recognition server

Status: implemented 2026-12-25 (checked with recorded speech; live use still to be tried).

Speech is recognized with faster-whisper on a machine with an NVIDIA GPU, so the game PC spends
almost no CPU on it. It is the fourth choice of recognizer (`audio-input.md`), next to the local ones.

## Shape
- Server: `lumi.listen_server_cli` (`listen/server.py`), a terminal program. Flags:
  `--model small.en|base.en|turbo` (default `small.en`, revisions pinned), `--device cuda|cpu`,
  `--host`, `--port` (8766), `--name`. The model is downloaded on first start (no question asked).
- Client: `RemoteRecognizer` (`listen/remote.py`) is a `SpeechRecognizer`. Voice detection and the
  sentence rules stay on the game PC (component `listen`), so audio is sent only around speech.
- Pairing works like the speech server's (`speech-server.md`): a 6-digit code, then a bearer token.
  The game PC keeps it in `data/listen_remote.json`, the server keeps hashes in `data/listen_server.json`.
  No mDNS: the address is typed.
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
`GET /api/listen-server` `{paired,name,url}`, `POST /api/listen-server/pair {address,code}`,
`GET /api/listen-server/status`, `DELETE /api/listen-server`. The page shows these under the
recognizer choice.

## Install (Linux x86_64, NVIDIA driver already there, no sudo)
Copy `src/`, `deploy/`, `pyproject.toml` to a folder, then `bash deploy/linux/install-listen.sh`
(about 3 GB with CUDA libraries and `small.en`). It writes `run-listen.sh` and `lumi-listen.service`.
Versions are locked in `deploy/linux/requirements-listen.txt`. Starting at boot needs the sudo
commands the script prints. Firewall: allow 8766/tcp.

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
