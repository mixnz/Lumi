# Docs index

Status: core app done; current milestones in `plan/README.md`.

Read this file first. Open only what the task needs.

- `overview.md` — intent, goals, non-goals, anti-goals, constraints, status
- `decisions.md` — decision log (what, why, who decided)
- `architecture/README.md` — pipeline diagram and index
  - `architecture/system.md` — stages, interfaces, deployment modes, events
  - `architecture/api.md` — HTTP routes, WebSocket events, settings
  - `architecture/ui.md` — web UI screens and flow
- `modules/README.md` — module index
  - `modules/capture.md` — pick a screen/window, region as ratios, change detection
  - `modules/ocr.md` — OCR engines, adding an engine, line locator, recognizer
  - `modules/ocr-text.md` — text handling shared by every engine: cleaning, holding, dedupe, read log
  - `modules/audio-input.md` — speech from a video or game as input
  - `modules/translation.md` — translator backends, providers, fixed words
  - `modules/profiles.md` — saved setups (several, one active)
  - `modules/manual-regions.md` — regions read only on a hotkey, global hotkeys
  - `modules/recognition-server.md` — speech recognition on a GPU machine
  - `modules/speech-server.md` — speech engine on another machine (design proposed)
  - `modules/overlay.md` — subtitle drawn over the game, near the scanned region
  - `modules/speech.md` — TTS code to bring in, speech queue, speed-up rule
- `ops/setup.md` — environment setup, run, tests
- `ops/speech-server-linux.md` — install and run the speech server on Ubuntu (from source, systemd, firewall)
- `ops/build.md` — portable package, port rule, release/update and server-mode notes
- `plan/README.md` — roadmap and open items
