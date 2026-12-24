# Audio input

Status: implemented 2026-12-25; live use with a video and a game still to be tried.

## Intent
Hear English speech from a browser video or a game, and get the same Vietnamese subtitle and
speech that screen text gets.

Non-goals: languages other than English, the microphone, one browser tab on its own, pausing
the video.
Anti-goals: hearing Lumi's own voice; words invented from music; stutter in the game.

## Flow
```
audio of one app -> VAD -> recognizer (re-run while speaking) -> finished sentence
    -> Pipeline.submit (translate -> subtitle -> speech, unchanged)
```

## Interfaces
- `AudioCapture`: `start(pid, on_block)`, `stop()`, `error`; delivers 16 kHz mono float32 blocks.
- `SpeechRecognizer`: `recognize(samples) -> words with start and end times`.
- The segmenter and the listening source know only these, so either side can be replaced
  (another model, a streaming model, another machine).

## Code (`src/lumi/listen/`)
| File | Holds |
|---|---|
| `base.py` | `RATE`, `Word(text, start, end)`, `CaptureError`, `AudioCapture`, `SpeechRecognizer`, `VoiceDetector` |
| `segmenter.py` | `Segmenter.feed(samples) -> list[str]`, `reset()`: the sentence rules |
| `recognizer.py`, `vad.py`, `model_files.py` | Parakeet, Silero, the `listen` component |
| `loopback_windows.py` | `LoopbackCapture.start(pid, on_block)`, `stop()` |
| `source.py` | `ListenSource`: `start(source_id)`, `stop()`, `reset()`, `status()` |

`watch.py` (`WatchSwitch`) picks the screen or the listening source from the profile. `POST /api/watch`
takes the window id for sound; nothing is captured from the screen. The subtitle over the game sits
near the bottom of the listened window (nothing is drawn while it is minimized). Waiting audio is
capped at 30 s (oldest dropped, logged).

## Capture
- Windows process loopback (`ActivateAudioInterfaceAsync`), include mode, on the process tree
  of the picked window. Other programs and Lumi's own voice are not heard.
- All tabs of a browser are one source.
- While the app is silent Windows still delivers blocks, so the last sentence is closed.
- Ducking lowers the captured level too (25% volume gives 25% level). The recognizer copes;
  no compensation unless real audio shows a need.

## Recognizer
Silero VAD + Parakeet TDT 0.6B v2 (int8, ONNX, through `sherpa-onnx`), CPU, 2 threads.
An optional component downloaded from the page (about 650 MB), pinned by SHA-256. Parakeet is
CC BY 4.0 (the component description names NVIDIA), Silero VAD is MIT. `sherpa-onnx` brings its own
ONNX Runtime; it works in one process with the one RapidOCR uses, loaded in either order.

## Sentence rules
- While speech goes on, the growing buffer is recognized every 1 s (skipped while busy).
- A sentence is sent when more words follow it and its words came out the same twice (punctuation and
  case are ignored: they flip between runs).
- From 5 s of buffer: cut at the last comma (at least 3 words before it, 2 after) and send the part
  before it, once that part came out the same twice. Lag matters more than whole sentences (owner).
- 0.6 s of silence closes the buffer and sends what is in it (1.2 s if it has no end mark).
- At 10 s: send the whole sentences; if there is only one, cut at the last comma.
- Nothing is recognized until the VAD hears speech.

## Profile and UI
- A profile reads either the screen or the sound, never both (a line would be spoken twice).
- Profile keys: `input` (`screen` | `audio`), `skip_backlog`.
- Source: the same window picker. Regions are not used with sound.
- Option "skip old lines when far behind": the subtitle still shows, the line is not
  spoken. Off by default; meant for videos. Threshold: more than 3 lines waiting.

## Required tests
- Segmenter with a fake recognizer and fake VAD: stable sentence sent once; silence closes;
  unfinished buffer waits longer; forced cut never splits a finished sentence; no speech, no call.
- Listening source with fake capture: stop and profile switch drop waiting audio.
- Capture that cannot start, or a source that closed, is reported in the UI.
- One slow test with the real model on a generated sound file.

## Checked on the built app (2026-12-25)
The component installed from the packaged app and 30 s of recorded speech played by a window came
out as eight correct lines, nothing captured from the screen. The subtitle sat inside the window,
centred near its bottom.

## Spike results (2026-12-25)
Generated Windows voices plus three human recordings; latency is from the last word to the
line being sent to translation.

| | Parakeet, re-run (chosen) | Nemotron streaming |
|---|---|---|
| Typical latency | 0.8-1.4 s | 1.4-2.5 s |
| Long speech without a pause | up to 5 s | about 2.4 s |
| Clean speech, word errors | 0-6% | 0-6% |
| Music 10 dB / 3 dB below the voice | 5% / 29% | 0% / 59% |
| Punctuation | good | weak, sentences run together |
| Busy, share of real time (4 threads) | 12-50% | 20-27% |

Music alone gave no words with either. Capture was checked with a player process and with
Edge playing a local file, while a second program was talking.

## Real speech (2026-12-25)
First 90 s after the intro of three recorded videos, continuous talk; i5-14400F, 2 recognizer
threads, unpinned, below normal priority. Lag is from the last word to the line being sent.

| Recording | Lag median / p95 | CPU average | RAM |
|---|---|---|---|
| 1 (without the comma cut) | 3.5 s / 6.4 s | 1.7 cores | 1.0 GB |
| 1 | 2.5 s / 4.9 s | 1.4 cores | 0.9 GB |
| 2 | 1.5 s / 3.8 s | 1.4 cores | 0.9 GB |
| 3 | 1.9 s / 3.3 s | 1.0 cores | 0.9 GB |

The 5 s threshold was chosen on recording 1 (3.5 s was worse there: p95 8 s). 1 thread is not enough
for comfort, and on efficiency cores decoding is 3 times slower. Nemotron streaming gave no end mark
for about 40 s of recording 1, so it is not an alternative as is.

## Open items
- Translation quality of lines cut at a comma is not checked.
- 10 minutes each with a browser video and a game: lag, split lines, CPU, game stutter.
- Not tried on game audio, nor while a game keeps the fast cores busy.
- A sentence is sometimes split: the VAD notices the next word late after a short pause.
- Apps whose window process does not own the sound (hosted or launcher windows).
- A recognition error stays in the header until the next sentence is heard.
- The capture's `stop` is not safe against a second `stop` at the same moment (window closing as Stop is pressed).
