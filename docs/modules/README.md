# Modules

Status: design drafted 2026-12-23.

Data flow: capture -> stabilize -> OCR -> clean/dedupe -> translate -> subtitle + speech queue.

- `capture.md` — pick a screen/window, region as ratios, change detection
- `ocr.md` — OCR engines, line locator, recognizer, preprocessing, cleanup and dedupe
- `translation.md` — translator backends, providers, fixed words (never-translate, glossary)
- `profiles.md` — saved setups: regions, glossary, never-translate words, translator, OCR timing
- `speech.md` — which TTS files to bring in, the speech queue and speed-up rule
