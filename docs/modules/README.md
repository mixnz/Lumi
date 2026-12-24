# Modules

Status: design drafted 2026-12-23.

Data flow: capture -> stabilize -> OCR -> clean/dedupe -> translate -> subtitle + speech queue.

- `capture.md` — pick a screen/window, region as ratios, change detection
- `ocr.md` — OCR engines, adding an engine, line locator, recognizer, preprocessing
- `ocr-text.md` — shared by every engine: cleaning, noise filter, holding doubtful reads, dedupe, read log
- `audio-input.md` — English speech from one app: capture, recognizer, sentence rules
- `recognition-server.md` — speech recognition on a GPU machine: server, pairing, install, speed
- `translation.md` — translator backends, providers, fixed words (never-translate, glossary)
- `profiles.md` — saved setups: regions, glossary, never-translate words, translator, OCR timing
- `manual-regions.md` — regions read only on a hotkey, the two hotkeys, the frame on screen
- `speech-server.md` — speech engine on another machine: terminal server, pairing, LAN discovery
- `overlay.md` — the subtitle drawn over the game, near the scanned region
- `speech.md` — which TTS files to bring in, the speech queue and speed-up rule
