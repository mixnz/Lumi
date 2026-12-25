# Decisions log

Only current decisions are kept, always: a decision that is superseded or no longer needed
for the code is deleted, not kept as history (git history keeps the past). Format: decision, reason,
decided by (owner / author).

- Phase 1 = text in -> translate -> subtitle + speech. Audio capture and STT come later
  as another input into the same pipeline. Owner.
- 2026-12-25: audio input (browser video and games) uses VAD plus a whole-utterance recognizer re-run while
  speaking, not a streaming model. Reason: translation needs whole sentences anyway and it is faster to the
  sentence; see `modules/audio-input.md`. Owner decided.
- 2026-12-25: a profile reads the screen or the sound, not both; skipping old spoken lines is an option,
  off by default. Owner approved the design.
- Phase 1 input is OCR of a screen region; a manual text input (paste/API) exists only for
  testing the core. Owner (OCR first), author (manual input for tests).
- Not game-specific: the source is any monitor or any app window; game specifics are
  profiles. Owner.
- Region is stored as ratios of the content (client) area, not of the window with borders,
  so windowed and borderless both work. Owner (ratios), author (client area).
- OCR only when the region changes and the text has stopped changing; same text twice in a
  row is ignored. Reason: dialogue fades/types in. Author.
- Speech never cuts a sentence in progress. New sentences queue; a longer queue raises the
  speaking speed up to a cap (default 1.5x, configurable). The subtitle shows as soon as the
  translation is ready. Owner.
- Translator backend is one OpenAI-compatible HTTP client. The same protocol covers a local
  LLM server, another machine, and cloud. A small offline MT model is a fallback
  backend, added later. Reason: three deployment modes, one code path. Author.
- Stack: Python backend (FastAPI) + web UI (React, below). Not Qt, not Electron/Tauri. Reason: owner worries
  about UI effort; a web UI is simple here and keeps the browser client path open. Author, owner agreed.
- Subtitle is shown inside the app window and, when switched on, in a transparent click-through window over the game (borderless or windowed; not exclusive fullscreen). Only Vietnamese, near the scanned region (above it, below when no room), at least the last 2 lines, newer lines push older ones up, each line fades out on its own after a time that grows with its length. Drawn with Pillow into a layered Win32 window (no extra dependency). Owner decided the behaviour, author chose the drawing method. A spoken line stays until its audio ends (+2 s), a line that cannot be spoken hides after 5 s, and a line waiting for its turn is not hidden early (owner chose 2 s; author refined the waiting rule).
- Stages are Python Protocols, in-process in phase 1; remote variants are HTTP clients
  implementing the same Protocol. Capture always runs on the machine with the screen.
  Author.
- No game, app or machine-specific names or paths in tracked files; those go in the
  git-ignored `AGENTS.local.md`. Spikes live in the git-ignored `spikes/` and are never
  committed. Only the needed TTS files are brought in from the prototype, one by one. Owner.
- Several regions per setup: the frame is captured once and cropped per region; each region has
  a name, an action (subtitle + speech, or subtitle only) and an OCR engine. Reason: story text
  and help boxes need different handling. Owner agreed, author designed.
- The preview is a JPEG fetched over HTTP only when needed, not a WebSocket stream. Author.
- Routes that expose the screen or load engines are limited to the local computer, even when the
  server listens on the network; a setting lifts the limit. Reason: the preview is a live view
  of the owner's screen. Author.
- Nothing is committed or pushed until the owner asks. Owner.
- App name: Lumi (package `lumi`, env prefix `LUMI_`). Owner.
- M1: lines are translated one at a time in arrival order on one worker thread (translation
  uses previous lines as context). On translator failure the subtitle event carries the error
  and the line is not spoken. Engine loads in the background and can be switched from the page
  or set with `LUMI_ENGINE`. Voice cloning and hardware detection are not brought in yet. Author.
- One small package; heavy parts (RapidOCR model + ONNX Runtime, CPU speech runtime) are optional components
  the user downloads from the page, verified by pinned checksums. RapidOCR is optional; Windows OCR is
  the default until it is installed. Reason: the package should be as light as possible. Owner.
- Default OCR is RapidOCR (recognizer only) on text lines located by Lumi's own locator, one CPU
  thread: ~125-220 ms, mean 99.5 on 14 hard lines, two-line subtitles read, empty regions give "".
  Windows OCR stays as an option (60 ms, 97.4 mean, loses words on pale text over bright
  backgrounds). Reason: the library's detector cost 1.2 s and 12 CPU-seconds per 4K crop; skipping
  it is faster and more accurate; see `modules/ocr.md`. Owner (default), author (method).
- Capture uses `windows-capture` (Windows Graphics Capture: works for windowed and borderless
  windows, even covered ones). The window frame includes the
  title bar and borders, so the region ratios apply to the client-area crop, and the process
  must be per-monitor DPI aware. Reason: verified on a real window. Author.
- Offline MT (`opus-mt-en-vi`) is not good enough for story text (mangles proper nouns), so the
  LLM + glossary backend is the default; a small offline model stays a possible fallback.
  Author.
- There is no default translator: the user ticks the cloud keys and local models they have. Provider presets
  (`LUMI_TRANSLATOR_PROVIDER`, comma list = failover chain) serve profiles and scripted setups. Owner decided.
- OCR uses up to 3 readings per line with a medoid pick, then dedupe against the last 5
  lines. Reason: +2 mean / +26 worst score for ~75 ms. Author.
- Profiles (`modules/profiles.md`): several saved setups, one active, switched at once; they
  hold regions, glossary, never-translate words, translator choice and OCR timing, but never
  API keys. Owner asked, author designed.
- Never-translate words and glossary terms are guaranteed by tagging, checking and a piecewise
  fallback, not left to the prompt (`modules/translation.md`). Reason: a prompt hint is not
  reliable; verified with a real cloud model. Owner asked, author designed.
- The OCR source polls at 4 Hz and reads a region only after it settled (300 ms); a region
  that never settles is read every 1.5 s. Author.
- Packaging: no installer; a PyInstaller folder zipped, run by `lumi.exe` (terminal + browser).
  Settings and keys live in `data/` beside the program; speech models in `models/`. Two
  editions: `lite` without PyTorch, `full` with it. Owner asked, author designed.
- Default port 18765, tried first, then the next 100, then a system-chosen one. Reason: outside
  the dynamic ranges and the ports of common tools. Author.
- API keys are saved in `data/engines.json` (plain JSON, local only, never returned by the
  API). Reason: a portable app needs them in its folder; the OS credential store would not
  travel with the folder. Open: encrypt with the OS user key if requested. Owner asked.
- Later, not built: update from GitHub releases; the same package as a server on another
  machine (`ops/build.md`). Owner.
- No OpenCV in the package: resize, blur, Sobel, box and max filters are NumPy (`ocr/image/imaging.py`,
  checked against OpenCV in tests, which keep it as a dev dependency). Reason: it was ~90 MB of
  the package (72 -> 43 MiB) for five simple operations; the locator costs ~20 ms more. Owner asked.
- The speech component pins `tokenizers<0.23`: version 1.0 removed `Tokenizer.encode`, which the
  `cpu` engine calls. Faster-speech (`pedalboard`) is its own small component, and unused image
  codecs are deleted from the package (43 -> 35 MiB). Author.
- Local translation is a component (llama.cpp Vulkan server + Hy-MT3 GGUF, installed on request) that
  Lumi starts and stops itself, not a server the user must run. Reason: the user must be able to
  translate offline without setting up another program. Owner asked.
- Other programs are lowered while Lumi speaks by changing each program's own session volume (not the master volume, not the Windows communications ducking). Reason: Lumi stays at full volume and the level and fade are Lumi's to control. Default on, 25%, built into the app. Owner decided.
- Translations are cached per provider and model, ignoring the earlier lines, with one global switch and a per-provider override (default on). Reason: repeated lines are free and instant; the owner can turn it off for a model whose answers depend on context. Owner asked for the switches.
- Translators are one flat list of entries: each saved API key (with its own label, provider and model) and each installed model of this PC is a row with its own "translate" and "cache" ticks; the ticked rows take turns and wrap around, several local models can run at once, saving a key never turns it on. Reason: spread rate limits across keys and models, choose per row what translates and what is cached. Owner decided; no migration of older settings files.
- A profile is one game or app: it holds the capture source and the regions, so each has its own subtitle area. Owner decided.
- 2026-12-24: the UI has no sidebar; profiles are a header menu, with one status sentence and one Start button,
  an always-visible compact subtitle dock, settings in four tabs, and regions edited in place with a form for the
  selected one only (`architecture/ui.md`). Reason: the sidebar was mostly empty and the page was crowded and
  hard to read. Plain CSS kept, no UI library (author). Owner approved the mockup.
- Regions can be `manual`: read only for N seconds after a hotkey (default `Ctrl+Alt+[` cycles, `Ctrl+Alt+]` scans, user can rebind); auto regions rest during a scan. Reason: help boxes appear between dialogue lines and need no constant reading. Owner decided.
- Speech server: a separate terminal program (CPU-light first, GPU/CPU selectable, Ubuntu from source, no Linux binary yet), paired by a 6-digit code, found by mDNS with manual address as fallback; the game PC never loads a speech model because of it, and uses an already loaded local engine only as a fallback. Owner decided Design approved 2026-12-23.
- The UI is React + Vite + TypeScript (one root, dark theme, small reusable components), built into the package; Node only for UI work. Reason: the page grew past what plain JS keeps tidy, and a big rewrite would risk the working app. Owner decided 2026-12-24.
- One entry point for developers: `uv run scripts/dev.py <command>` (setup, dev, run, test, build). `dev` restarts the backend on Python changes and Vite hot-reloads the page. Owner approved 2026-12-24.
- Requests with a foreign `Host` or `Origin` are refused (`architecture/api.md`). Reason: the loopback rule
  alone let any page in the owner's browser control Lumi and, by DNS rebinding, see the screen. Author.
- Stopping or switching the speech engine drops the waiting lines and reports them as skipped. Reason: the old
  voice must not keep reading a backlog over the new one. Author.
- 2026-12-24: the server pushes the state the page shows over `/ws`; the page does not poll. Reason: several timers asked for the same things every few seconds, in every open window.
- 2026-12-24: an OCR engine only returns lines (`ocr/base.py`); filtering, cleaning, holding and dedupe are shared.
  Reason: engines can be swapped without losing the accuracy work. Owner asked; author designed.
- 2026-12-24: developer mode (off by default) adds the read log and shows English and the reading scores on the
  overlay, which otherwise stays Vietnamese only. Reason: trace wrong lines. Owner decided.
- 2026-12-24: Vietnamese text is read with VietOCR seq2seq on the CPU, exported to ONNX
  (`modules/ocr.md`). Reason: Windows and PP-OCR cannot read it; no GPU contention with the game,
  no PyTorch in the app. Owner decided.
- 2026-12-24: Vietnamese readings of one line are merged by word voting, and glued English words are
  split (`modules/ocr-text.md`). Reason: each reading gets other words wrong. Owner decided; waiting
  2 s before an early release was accepted by the owner for the accuracy.
- 2026-12-24: Vietnamese marks are corrected with syllable-pair counts from film subtitles, built on the
  user's machine and never published. Reason: fixes most wrong words; Wikipedia counts broke dialogue
  words, and the subtitle data's terms for passing it on are unclear. Owner decided.
- 2026-12-25: speech can be recognized by faster-whisper on a second machine with a GPU
  (`modules/recognition-server.md`), a separate program from the speech server since the two run on
  different machines. Reason: `small.en` needs 3-4 s on the game PC's CPU, 0.5 s on an old GPU. Owner decided.
- 2026-12-25: the recognition server ships the way the speech server does: a Windows package (`LumiListen`, CUDA
  libraries downloaded only for an NVIDIA GPU) and its own `install-listen.sh` on Linux, beside `install-speech.sh`. Owner decided.
