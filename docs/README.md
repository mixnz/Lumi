# Docs index

Status: design approved 2026-12-23; M1 (core pipeline) implemented.

Read this file first. Open only what the task needs.

- `overview.md` — intent, goals, non-goals, anti-goals, constraints, status
- `decisions.md` — decision log (what, why, who decided)
- `architecture/README.md` — pipeline diagram and index
  - `architecture/system.md` — stages, interfaces, deployment modes, events
  - `architecture/api.md` — HTTP routes, WebSocket events, settings
  - `architecture/ui.md` — web UI screens and flow
- `modules/README.md` — module index
  - `modules/capture.md` — pick a screen/window, region as ratios, change detection
  - `modules/ocr.md` — OCR engines, line locator, recognizer, text cleanup and dedupe
  - `modules/translation.md` — translator backends, providers, fixed words
  - `modules/profiles.md` — saved setups (several, one active)
  - `modules/manual-regions.md` — regions read only on a hotkey, global hotkeys
  - `modules/speech-server.md` — speech engine on another machine (design proposed)
  - `modules/overlay.md` — subtitle drawn over the game, near the scanned region
  - `modules/speech.md` — TTS code to bring in, speech queue, speed-up rule
- `ops/setup.md` — environment setup, run, tests
- `ops/speech-server-linux.md` — install and run the speech server on Ubuntu (from source, systemd, firewall)
- `ops/build.md` — portable package, port rule, release/update and server-mode notes
- `plan/README.md` — roadmap and open items
