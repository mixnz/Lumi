# Speech

Status: M1 implemented 2026-12-23 (queue, speed rule, engine host, trimmed TTS engine).
Code: `src/lumi/speech/speech_queue.py`, `speech/audio_speed.py`, `speech/player.py`, `speech/engine_host.py`, `speech/engine.py`, `speech/model_pins.py`.

## Speech queue (`speech/speech_queue.py`)
`SpeechQueue(synthesizer, player, voice_key, speed_step, speed_cap, stretch, on_status, on_skipped)`
- `enqueue(text)`, `start()`, `stop()`, `waiting` (lines whose playback has not started).
- Two threads: one synthesizes the next line while the other plays the current one (one line
  of lookahead, no gap between lines).
- A line in progress is never interrupted; `AudioPlayer.play` has no cancel.
- `clear()` (another profile became active) drops the waiting lines without reporting them; the line being
  played is finished.
- `stop()` (engine switch, shutdown) finishes the line being played and reports the waiting ones through
  `on_skipped`. `SoundDevicePlayer` plays one line at a time, so an old queue and a new one cannot overlap.
- `speed_for_waiting(waiting, step, cap)`: 0 or 1 waiting -> 1.0; each further waiting line
  adds `step`; capped at `cap`. Chosen when a line starts. Defaults 0.1 and 1.5
  (`LUMI_SPEED_STEP`, `LUMI_SPEED_CAP`, cap range 1.0-2.0).
- A speed above 1.0 time-stretches the audio (`audio_speed.change_speed`, Rubber Band via
  optional `pedalboard`; without it audio is spoken at normal speed).
- The player (`speech/player.py`) follows each line with 0.25 s of silence so the sound device's buffer does
  not cut the end. The synthesizer's own output ends quietly.
- Ducking (`speech/ducking.py`, `speech/ducking_windows.py`): while a line plays, the volume of the other programs' audio
  sessions (not Lumi's) falls to `level` of their own volume in 0.25 s and returns in 0.6 s; it is held
  0.7 s after the last line so lines in a row do not pump. New sessions are picked up every 0.25 s; a
  slider the user moves meanwhile becomes that program's new normal. Originals are saved to
  `data/ducking_state.json` and put back at exit and at the next start (a killed Lumi cannot do it
  itself). `Ducker` is an interface (`NullDucker` off Windows); settings in `data/audio.json`.
  Programs using exclusive-mode audio are not affected.
- A line whose synthesis or playback fails is reported through `on_skipped` and the queue
  continues. Status events: `speaking` (with waiting and speed) and `idle`.
- No line is dropped by default. Skipping stale lines under heavy backlog is an open item.
- Tests: `tests/test_speech_queue.py`, `tests/test_audio_speed.py` (fake synthesizer/player).

## Engine (`speech/engine.py`, `speech/model_pins.py`, `speech/engine_host.py`)
- `VieneuSynthesizer(profile)`: profiles `gpu`, `cpu`, `cpu-light`; one lock around engine
  calls; warms up with one throwaway call (the first call is slow). Methods:
  `list_preset_voices() -> [(label, sdk_name)]`, `synthesize(text, voice_key) -> float32`.
- Models are loaded from Hugging Face revisions pinned in `model_pins.py`; each profile
  downloads only its own files. To upgrade, change the hash and run `pytest -m slow`.
- `EngineHost`: loads an engine in a background thread, states `none|loading|ready|failed`,
  keeps the error on failure and keeps serving. Loading another engine first unloads the
  old speech queue. `ready` means lines can be spoken: a failure while the new queue is set up is `failed`.
- Slow tests: `tests/test_tts_integration.py` (`pytest -m slow`; `LUMI_TEST_ENGINE=gpu|cpu|cpu-light`).

## Not brought in yet (add only when a milestone needs it)
Voice cloning and the voice library, hardware detection and engine suggestion, download
progress monitoring, the pronunciation dictionary. The earlier TTS prototype's location is
in `AGENTS.local.md`; copy file by file.

## Timing facts
The first call after load is slow: the warm-up runs inside `VieneuSynthesizer.__init__`.
Short-line latency measured in M0 (one line of 30-95 characters, 2-6 s of audio):
GPU engine 0.2-0.45 s (real-time factor 0.07-0.10); light CPU engine 0.5-0.85 s (0.19-0.34).
So speech starts well under a second after the translation arrives, and a line is
synthesized much faster than it is spoken, which is why the speed-up rule only has to cover
bursts of lines. Long-text figures are in `AGENTS.local.md`.
