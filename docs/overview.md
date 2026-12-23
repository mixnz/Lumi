# Overview

Status: design approved 2026-12-23; M0-M3 implemented (capture, OCR source, translate, speech, profiles). Remote backends are next.

## Intent
While playing a game, the owner sees English dialogue text on screen. The app reads that text from the screen, translates it to Vietnamese, shows the
Vietnamese subtitle and speaks it, so the owner can follow the story in Vietnamese.
Personal use first, one machine (hardware details in `AGENTS.local.md`).

## Goals
- Phase 1 input is **OCR of a user-chosen screen region**, not tied to one game.
- Source can be a whole monitor or a single app window. The app shows a live preview and
  the user drags the OCR region on it.
- The region is stored as **ratios of the captured content area**, so switching between
  windowed and borderless keeps it correct.
- Output: Vietnamese subtitle in the app window and Vietnamese speech.
- Speech never cuts a sentence in progress; a growing queue is spoken faster instead.
- Every stage can run locally, on another machine, or on a cloud API, chosen by config.
  Phase 1 runs everything on one machine.
- Later inputs plug into the same pipeline: system/app audio, web video audio (VAD + STT).
- Later clients: a browser client and other platforms.

## Non-goals (phase 1)
- Audio capture and speech-to-text.
- In-game subtitle overlay (subtitle shows in the app window only).
- Browser or other-platform clients, accounts, public internet exposure.
- Exclusive-fullscreen capture guarantees (use windowed or borderless).

## Anti-goals
- Speech that cuts off, or that falls far behind with no way to catch up.
- Repeating the same line many times, or translating half-typed text.
- Using so much GPU that the game stutters (the GPU is shared with the game).
- Per-game hard-coded logic. Game specifics live in profiles (region, glossary) only.

## Constraints
- Windows first. Python 3.12, web UI served on localhost.
- The GPU is shared with the game. The VieNeu GPU engine uses roughly 1.7-4 GB VRAM
  (measured on the owner's machine, see `AGENTS.local.md`); a local LLM adds more. Remote and
  cloud backends exist partly for this reason.
- TTS model is VieNeu-TTS v3 Turbo (Apache 2.0 weights), used for non-commercial purposes.
