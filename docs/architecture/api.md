# API

Status: implemented. Code: `src/lumi/api.py` (wiring), `routes/` (one module per topic), `translate/translators.py`,
`speech/speech_control.py`, `request_guard.py`, `screen/capture_service.py`, `profiles.py`, `hub.py`, `config.py`.
Default bind `127.0.0.1:18765` (see `ops/build.md` for the port rule); there is no login, so keep it on localhost or a trusted network.
Routes that show or control the owner's screen or setup (`/api/sources`, `/api/capture*`,
`/api/regions`, `/api/ocr-test`, `/api/engine`, `/api/watch`, `/api/engines*`, changing profiles) answer 403 to any client that is not on the computer running
Lumi (loopback address), even if the server is bound to the network. `LUMI_ALLOW_REMOTE_CONTROL=1`
switches this off. The page, `/api/text`, `/api/status` and the WebSocket stay open
to the trusted network, so another device can show the subtitles.

Every request and WebSocket is also checked against other web sites (`request_guard.py`), whatever the client
address: `Host` must be an IP address or a name of this computer (`localhost`, the machine name, `.local`, its
full name, `LUMI_HOST`), and an `Origin` header, when sent, must be that same address. Otherwise 403 (the
WebSocket is closed). Opening Lumi under another DNS name (a router or VPN alias) is refused: use the IP.

## HTTP
| Route | Purpose |
|-------|---------|
| `GET /` | the web page |
| `POST /api/text` `{text}` | queue an English line (1-2000 chars); 202, 400 if empty/too long |
| `GET /api/status` | engine state, engine profiles, translator settings, speech queue length |
| `POST /api/engine` `{profile}` | load a speech engine in the background; 400 unknown, 409 busy; once it is ready it is remembered in `data/voice.json` and loaded at the next start (`LUMI_ENGINE` wins when set) |
| `GET /api/profiles` | `{active, profiles: [{id, name}]}` |
| `GET /api/profile`, `GET /api/profiles/{id}` | the active / a profile in full (`modules/profiles.md`); 404 unknown |
| `POST /api/profiles` `{name, copy_from?}` | create (optionally copy); 201; 400 bad or duplicate name |
| `PUT /api/profiles/{id}` | replace a profile; applied at once if active; 400 invalid (nothing saved) |
| `POST /api/profiles/{id}/activate` | switch the active profile; 400 if it cannot be applied |
| `DELETE /api/profiles/{id}` | delete; 400 for the last profile |
| `GET /api/engines` | `{translators: [{name, local, configured, has_key, key_count, model, base_url, default_model, default_base_url}] (the providers, for the add form), entries: [{id, kind: cloud\|local, label, provider, model, base_url, has_key, key_hint, enabled, cache, state?, error?}], ocr: {windows, rapidocr, vietocr}}`; `key_hint` is `…` plus the last 4 characters, never a key |
| `POST /api/engines/entries` `{provider, label?, api_key?, model?, base_url?}` | save one key or server address as a new entry (switched off, cached); 400 invalid |
| `PUT /api/engines/entries/{id}` `{label?, api_key?, model?, base_url?, enabled?, cache?}` | change an entry (`api_key` omitted keeps the key); for a model of this PC (`id` = `local:<component>`) only `enabled` and `cache`; the answer may carry a `warning` (an entry that is on cannot be used, or the active profile cannot be applied) |
| `DELETE /api/engines/entries/{id}` | remove an entry and its key; 400 for a model of this PC |
| `POST /api/engines/entries/{id}/test` | translate one short line with that entry only, without the cache: `{ok, text, ms}` or `{ok: false, error}` |
| `GET/PUT /api/hotkeys` | `{cycle, scan, seconds, errors}` of the manual-region hotkeys; 400 if invalid (`modules/manual-regions.md`) |
| `GET/DELETE /api/listen-server`, `POST /api/listen-server/pair`, `GET /api/listen-server/status`, `GET /api/listen-server/discover` | the paired recognition server (`modules/recognition-server.md`) |
| `GET/POST/DELETE /api/speech-server[/pair]`, `GET /api/speech-server/discover`, `/status` | the paired speech server, finding servers (mDNS, ~3 s), a server's state (`modules/speech-server.md`); `POST /api/engine` also takes `remote` |
| `GET/PUT /api/developer` | `{enabled}`: developer mode (`modules/overlay.md`, `modules/ocr-text.md`) |
| `GET/PUT /api/overlay` | `{enabled, font_size, background, offset}` of the in-game subtitle (`modules/overlay.md`) |
| `GET/DELETE /api/cache` | `{entries}`: how many lines the translation cache holds; `DELETE` empties it (each translator entry has its own `cache` tick) |
| `GET /api/local-llm` | `{models: [{id, title, port, state: stopped\|starting\|running\|failed, error}]}` for the installed translation models |
| `POST /api/local-llm/{id}` | start that model's own server (409 when the files are missing); when nothing is switched on to translate yet it is switched on |
| `DELETE /api/local-llm/{id}` | stop that model's server
| `GET/POST/DELETE /api/watch` | status / start / stop reading what the active profile reads: `{watching, error}`. A profile with `input: audio` needs `POST {source_id: "window:<hwnd>"}`; 400 with the reason (not a window, gone, component missing, capture refused) |
| `GET /api/sources` | `{sources: [{id, kind, title, width, height}], engines: {windows, rapidocr, vietocr}}` (engine value = usable: packages installed; RapidOCR needs its component, VietOCR its model folder) |
| `GET /api/capture` | `{running, source_id, frame: {width, height, age_ms} \| null, still}` (`still`: `frame` is the kept picture, not a live frame) |
| `POST /api/capture/snapshot` `{source_id}` | keep one picture of the source for drawing and OCR tests (captures just long enough to get one frame, unless that source is already being captured); 400 unknown, gone, no picture, or another source is being read |
| `POST /api/capture` `{source_id}` | start capturing (replaces the current source); 400 unknown or gone |
| `DELETE /api/capture` | stop capturing |
| `GET /api/capture/preview` | the live frame, else the kept picture, as JPEG (max 1280 px wide, `no-store`); 404 before the first one |
| `GET/PUT /api/regions` | the active profile's regions, each with `mode` `auto`\|`manual` (replace the whole list); 400 if invalid |
| `POST /api/ocr-test` `{region}` | read one region (saved or not) from the latest frame: `{text, ms, box}`; 400 bad region, 409 no frame yet, 503 engine unavailable |

## WebSocket `/ws`
Server -> client JSON events. The first message is the current `engine` state, the second the current `state`.
`state` goes only to clients that may use the guarded routes (see above).
- `caption`: `{text, final}`: speech as heard (a profile with `captions_only`)
- `hearing`: `{text}`: the words of a sentence not finished yet, when translating; "" once there are none
- `line`: `{line, english}`: a sentence has arrived; `subtitle`, `audio` and `skipped` of it carry the same `line`,
  so the history keeps one row per sentence
- `audio`: `{line}`: the voice of that sentence is made
- `state`: `{watch: {watching, error}, capture: {running, source_id, frame: {width, height} | null},
  local_models: [{id, state, error}], components: [{id, state}], revision}`. Sent on connect, then only when it
  changed (checked every second and right after a request that changed something). `revision` changes after every
  successful request other than GET and after a restart: the page reads settings again when it does.
- `engine`: `{state, profile, error}` (`none|loading|ready|failed`)
- `subtitle`: `{english, vietnamese, spoken, error, source, line}` (`source` = region name or null); on translator failure `vietnamese` is
  empty, `spoken` false and `error` set (the page shows the error and the English line)
- `speech`: `{state: speaking|idle, waiting, speed}`
- `skipped`: `{text, error, line}` a Vietnamese line that could not be spoken (for example no
  engine loaded yet)

## Settings (environment, `config.py`)
`LUMI_HOST`, `LUMI_PORT`, `LUMI_DATA_DIR` (default `data/` in the application folder), `LUMI_NO_BROWSER`, `LUMI_ENGINE` (load at startup),
`LUMI_TRANSLATOR_PROVIDER` (preset or comma list), `LUMI_<NAME>_API_KEY`, `LUMI_<NAME>_MODEL`,
`LUMI_TRANSLATOR_BASE_URL`, `LUMI_TRANSLATOR_MODEL`, `LUMI_TRANSLATOR_API_KEY`,
`LUMI_TRANSLATOR_TIMEOUT`, `LUMI_SPEED_STEP`, `LUMI_SPEED_CAP`,
`LUMI_VOICE` (empty: first preset), `LUMI_ALLOW_REMOTE_CONTROL` (0/1, default 0). Invalid values stop startup with a clear message.

## Tests
`tests/test_api.py` drives the real app with fake translator, synthesizer and player through
`TestClient` including the WebSocket; `tests/test_api_capture.py` does the same for the capture
routes with a fake lister, an image-file grabber and a recording OCR engine;
`tests/test_config.py`, `tests/test_glossary.py`, `tests/test_regions.py`.
