# AGENTS.md

Live game translator: reads English text from a screen region (OCR), translates it to
Vietnamese, shows the subtitle and speaks it. Later: audio input (STT), browser client.

- Start here, then read `docs/README.md` (the doc index). Open only the docs you need.
- Docs are layered and living. Update the existing doc for a topic; never create dated
  spec/plan files and never create `docs/superpowers/`.
- Add any new doc to the nearest `README.md` index in the same change.
- Docs, code identifiers and code comments are in English.
- Machine-specific facts (paths, hardware, where the reusable TTS code is) live in
  `AGENTS.local.md`. It is git-ignored: never commit or push it, and never copy its content
  into tracked files. Read it if it exists.
- Tracked files must not name other folders on this machine, nor specific games or apps.
  Use generic wording ("a game", "a local LLM server").
- Throwaway experiments go in `spikes/` (git-ignored, never committed).
- Bring in code from the earlier TTS prototype only file by file, only what is needed
  (see `docs/modules/speech.md`); never copy the whole prototype.
- Developer commands: `uv run scripts/dev.py <setup|dev|run|test|build>`. Web page sources: `frontend/` (React).
- Run: see `docs/ops/setup.md` (`python -X utf8 -m lumi`). Tests: `python -X utf8 -m pytest`
  (`-m slow` loads the real TTS model).
- Docs hold only current decisions and facts, always: delete anything superseded or no
  longer needed for the code instead of keeping it as history (git history keeps the past).
- Hard rule: every stage (source, OCR, translate, speak) sits behind an interface so it can
  run locally, on another machine or in the cloud without changing the pipeline.
