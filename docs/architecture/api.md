# API

Status: implemented. Code: `src/lumi/api.py`, `capture_service.py`, `profiles.py`, `hub.py`, `config.py`.
Default bind `127.0.0.1:18765` (see `ops/build.md` for the port rule); there is no login, so keep it on localhost or a trusted network.
Routes that show or control the owner's screen or setup (`/api/sources`, `/api/capture*`,
`/api/regions`, `/api/ocr-test`, `/api/engine`, `/api/watch`, `/api/engines*`, changing profiles) answer 403 to any client that is not on the computer running
Lumi (loopback address), even if the server is bound to the network. `LUMI_ALLOW_REMOTE_CONTROL=1`
switches this off. The page, `/api/text`, `/api/status`, the glossary, never-translate words and the WebSocket stay open
to the trusted network, so another device can show the subtitles.

## HTTP
| Route | Purpose |
|-------|---------|
| `GET /` | the web page |
| `POST /api/text` `{text}` | queue an English line (1-2000 chars); 202, 400 if empty/too long |
| `GET /api/status` | engine state, engine profiles, translator settings, speech queue length |
| `POST /api/engine` `{profile}` | load a speech engine in the background; 400 unknown, 409 busy |
| `GET/PUT /api/glossary` | the active profile's glossary (`{term: wording}`, always applied); 400 if invalid |
| `GET/PUT /api/never-translate` | the active profile's never-translate words (list of text); 400 if invalid |
| `GET /api/profiles` | `{active, profiles: [{id, name}]}` |
| `GET /api/profile`, `GET /api/profiles/{id}` | the active / a profile in full (`modules/profiles.md`); 404 unknown |
| `POST /api/profiles` `{name, copy_from?}` | create (optionally copy); 201; 400 bad or duplicate name |
| `PUT /api/profiles/{id}` | replace a profile; applied at once if active; 400 invalid (nothing saved) |
| `POST /api/profiles/{id}/activate` | switch the active profile; 400 if it cannot be applied |
| `DELETE /api/profiles/{id}` | delete; 400 for the last profile |
| `GET /api/engines` | `{translators: [{name, local, configured, has_key, model, base_url, default_model, default_base_url}], default_provider, ocr: {windows, rapidocr}}`; never the keys |
| `PUT /api/engines/{name}` `{api_key?, model, base_url}` | save a provider (`api_key` omitted keeps the saved key, `""` removes it); 400 invalid; the answer may carry a `warning` if the active profile can no longer be applied |
| `DELETE /api/engines/{name}` | remove a provider's saved settings |
| `PUT /api/engines` `{default_provider}` | the application default chain, `"a,b"` = a then b as failover |
| `POST /api/engines/{name}/test` | translate one short test line with that provider: `{ok, text, ms}` or `{ok: false, error}` |
| `GET /api/components` | `{components: [{id, title, description, size_mb, requires, state: missing\|installing\|ready\|failed, progress, error}]}`; empty list when components are not enabled |
| `POST /api/components/{id}/install` | start downloading and installing (202; repeated calls while installing are ignored); 404 unknown |
| `DELETE /api/components/{id}` | remove the component's files; 404 unknown, 409 while installing |
| `GET/PUT /api/ducking` | `{enabled, level}`: lower the other programs while Lumi speaks; `level` 0-100 = percent of their volume they keep (default on, 25); 400 outside 0-100 |
| `GET /api/local-llm` | `{state: stopped\|starting\|running\|failed, model, error, models: [{id, title}], port}` |
| `POST /api/local-llm` | `{model}`: start the translation server (409 when the files are missing); sets `local` as the default provider when none is set |
| `DELETE /api/local-llm` | stop the server and forget the model |
| `GET/POST/DELETE /api/watch` | status / start / stop reading the regions of the captured source: `{watching, error}` |
| `GET /api/sources` | `{sources: [{id, kind, title, width, height}], engines: {windows, rapidocr}}` (engine value = usable: packages installed; RapidOCR needs its component) |
| `GET /api/capture` | `{running, source_id, frame: {width, height, age_ms} \| null}` |
| `POST /api/capture` `{source_id}` | start capturing (replaces the current source); 400 unknown or gone |
| `DELETE /api/capture` | stop capturing |
| `GET /api/capture/preview` | latest frame as JPEG (max 1280 px wide, `no-store`); 404 before the first frame |
| `GET/PUT /api/regions` | the active profile's regions (replace the whole list); 400 if invalid |
| `POST /api/ocr-test` `{region}` | read one region (saved or not) from the latest frame: `{text, ms, box}`; 400 bad region, 409 no frame yet, 503 engine unavailable |

## WebSocket `/ws`
Server -> client JSON events. The first message is the current `engine` state.
- `engine`: `{state, profile, error}` (`none|loading|ready|failed`)
- `subtitle`: `{english, vietnamese, spoken, error, source}` (`source` = region name or null); on translator failure `vietnamese` is
  empty, `spoken` false and `error` set (the page shows the error and the English line)
- `speech`: `{state: speaking|idle, waiting, speed}`
- `skipped`: `{text, error}` a Vietnamese line that could not be spoken (for example no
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
