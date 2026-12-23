# Plan

Status: design approved 2026-12-23; M1-M3 done. Task checklists are kept outside the repo
(`~/.ai-scratch/lumi/<milestone>.md`).

| Milestone | Status | Note |
|-----------|--------|------|
| M0 Spikes | mostly done 2026-12-23 | Done: OCR engines and preprocessing (`modules/ocr.md`), capture library (`modules/capture.md`), short-line TTS latency (`modules/speech.md`), offline MT and a 3B LLM (`modules/translation.md`). Left: pick the translator model. Spikes stay in git-ignored `spikes/` |
| M1 Core pipeline | done 2026-12-23 | Manual text -> translate -> subtitle -> speech queue; see `modules/speech.md`, `modules/translation.md`, `architecture/api.md` |
| M2 Capture and region UI | done 2026-12-23 | Sources, frame grabber, OCR engines, multi-region editor, Test OCR; see `modules/capture.md`, `modules/ocr.md` |
| M3 OCR source | done 2026-12-23 | Change detection, consensus, dedupe, never-translate and glossary guarantee; line locator and fast RapidOCR (default engine); see `modules/capture.md`, `modules/ocr.md`, `modules/translation.md`. Not yet tried on live game footage |
| M4 Profiles and settings | doing | Profiles with their settings are done (`modules/profiles.md`); left: pick the profile by running app/window, voice and speed per profile, hardware suggestions |
| M4b Packaging | doing | One small zip (35 MiB) plus optional components downloaded from the page (OCR, CPU speech, faster speech, local translation with llama.cpp), checked by SHA-256; see `ops/build.md`. Both components verified in the built exe (OCR reads a 4K screen in ~120 ms; the `cpu-light` speech engine loads). Left: GPU speech component (PyTorch), clean-machine test |
| M5 Remote backends | todo | HTTP clients for translator/TTS/OCR on another machine or cloud; speech server phases 1-3 done (`modules/speech-server.md`), Ubuntu install done (`ops/speech-server-linux.md`), left: health check, optional translate/OCR on the server |
| M6 React UI | doing | Vite + TS islands in `frontend/` (`architecture/ui.md`): general settings page and the profile tabs (glossary, advanced) done; only the region editor (preview, canvas, source list) left; the rest of the page is React |
| Later | idea | Audio input (VAD + STT); browser client; GitHub-release updater; server package (`ops/build.md`) |

## Open items
- Run the OCR source on live game footage; tune `poll_ms`, `stable_ms` and the change thresholds.
- More OCR samples: other games/fonts, dark text on light backgrounds, UI text.
- OCR locator: regions much taller than the text are not located reliably; text over fire-like
  texture can lose letters; try subtitles with an outline or a box, and non-Latin text (`modules/ocr.md`).
- OCR option: vote words over several frames of the same line (backgrounds move) for the hardest lines.
- OCR misreads of a fixed word are not matched (exact matching); consider fuzzy matching.
- Default translator: choose between local Hy-MT3 (1.8B / 7B) and cloud `deepseek-flash`;
  try a CUDA llama.cpp build and Gemma 4 E4B with thinking off (`modules/translation.md`).
- Provider failover is set by environment only; the profile page takes a provider list as text.
- Run M1 end to end with a real translator model (M1 was verified with a stub server).
- Under heavy backlog, skip stale lines or keep speeding up? (owner, after M1 testing)
- Word lists for the noise filter (`modules/ocr.md`): the FrequencyWords repo (OpenSubtitles counts, CC-BY-SA 4.0 content, MIT code) is a candidate for a Vietnamese list and for dialogue words the English list lacks ("ye", "thou"). Not used yet; its short entries ("wa", "av") are noise, so cap at the first ~20,000 words and ignore short ones.
