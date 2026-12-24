# Plan

Status: M0-M3 and M6-M8 done; M4, M4b, M5 and M9 in progress. Task checklists are kept outside the repo
(`~/.ai-scratch/lumi/<milestone>.md`).

| Milestone | Status | Note |
|-----------|--------|------|
| M0 Spikes | done | OCR engines and preprocessing (`modules/ocr.md`), capture library (`modules/capture.md`), short-line TTS latency (`modules/speech.md`), translation models (`modules/translation.md`). Spikes stay in git-ignored `spikes/` |
| M1 Core pipeline | done 2026-12-23 | Manual text -> translate -> subtitle -> speech queue; see `modules/speech.md`, `modules/translation.md`, `architecture/api.md` |
| M2 Capture and region UI | done 2026-12-23 | Sources, frame grabber, OCR engines, multi-region editor, Test OCR; see `modules/capture.md`, `modules/ocr.md` |
| M3 OCR source | done 2026-12-23 | Change detection, consensus, dedupe, never-translate and glossary guarantee; line locator and fast RapidOCR (default engine once installed); see `modules/capture.md`, `modules/ocr.md`, `modules/translation.md`. |
| M4 Profiles and settings | doing | Profiles with their settings are done (`modules/profiles.md`); left: pick the profile by running app/window, voice and speed per profile, hardware suggestions |
| M4b Packaging | doing | One small zip (38 MiB) plus optional components downloaded from the page (OCR, CPU speech, faster speech, local translation with llama.cpp), checked by SHA-256; see `ops/build.md`. OCR and CPU speech verified in the built exe (OCR reads a 4K screen in ~120 ms; the `cpu-light` speech engine loads). Left: GPU speech component (PyTorch), clean-machine test |
| M5 Remote backends | doing | Done: translator over HTTP (cloud or another machine), speech server phases 1-3 (`modules/speech-server.md`), its Ubuntu install from source (`ops/speech-server-linux.md`). Left: periodic health check, Linux binary, optional translate/OCR on the server |
| M6 React UI | done 2026-12-24 | The whole page is React (Vite + TS); plain JS is gone; see `architecture/ui.md` |
| M7 UI redesign | done 2026-12-24 | See `architecture/ui.md` |
| M8 Resource tuning | done 2026-12-24 | Less CPU with identical output; see `modules/capture.md`, `modules/overlay.md` |
| M9 Audio input | doing | Built and checked in the packaged app; left: live try with a video and a game (`modules/audio-input.md`) |
| Later | idea | Browser client; GitHub-release updater |

## Open items
- More OCR samples: other games/fonts, dark text on light backgrounds, UI text.
- OCR locator: regions much taller than the text are not located reliably; text over fire-like
  texture can lose letters; try subtitles with an outline or a box, and non-Latin text (`modules/ocr.md`).
- OCR option: vote words over several frames of the same line (backgrounds move) for the hardest lines.
- OCR misreads of a fixed word are not matched (exact matching); consider fuzzy matching.
- Under heavy backlog, skip stale lines or keep speeding up? (owner, after M1 testing)
- Word lists for the noise filter (`modules/ocr.md`): the FrequencyWords repo (OpenSubtitles counts, CC-BY-SA 4.0 content, MIT code) is a candidate for a Vietnamese list and for dialogue words the English list lacks ("ye", "thou"). Not used yet; its short entries ("wa", "av") are noise, so cap at the first ~20,000 words and ignore short ones.
- Vietnamese OCR (component `ocr-vi`, model in release `vietocr-model-1`): try it in live play; time per line (0.3-1.5 s); check the line locator on more subtitle styles
  (`modules/ocr.md`).
