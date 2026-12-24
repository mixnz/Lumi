# System

Status: implemented: screen capture -> regions -> OCR, or the sound of one window -> speech
recognition; then translate -> subtitle -> speech, with profiles; manual text also works.

## Process model
One Python process (FastAPI) in phase 1. One pipeline task per session. Heavy stages (OCR,
translate, TTS) run in worker threads so the event loop and the preview stay responsive.
State is in memory except settings and profiles (JSON files under `data/`).

## Stage interfaces (Python Protocols)
Each stage is a Protocol; the pipeline only knows the Protocol.
- `SourceLister.list_sources()` and `FrameGrabber` (`start(source_id)`, `stop()`, `latest()`
  -> RGB content area): always run where the screen is (`modules/capture.md`).
- `Region`: name, `(x, y, w, h)` ratios 0..1 of the content area, action, OCR engine.
- `OcrEngine.recognize(rgb) -> str` takes a raw crop and preprocesses it itself.
- `Translator`: `translate(text, recent_lines) -> str`.
- `Synthesizer`: brought in from the earlier TTS prototype (`synthesize(text, voice_key) -> ndarray`).
- `AudioPlayer`: plays an array on the chosen output device.
- `AudioCapture`, `SpeechRecognizer`, `VoiceDetector`: the sound input (`modules/audio-input.md`).
- A source hands finished lines to `Pipeline.submit`; `WatchSwitch` runs the one the profile asks for.

## Deployment modes
| Mode | How |
|------|-----|
| All local | In-process implementations (phase 1). |
| Server machine | The stage is an HTTP client implementing the same Protocol; the other machine runs the stage as a service. |
| Cloud API | Same HTTP client with a cloud base URL and key (translator first, TTS/OCR later). |
Selection is per stage in settings. Capture stays on the screen machine; the client sends
cropped images or text over the network.

## Events to the UI (WebSocket)
`engine`, `subtitle`, `speech`, `skipped` (see `api.md`). The preview is not an event: the
page polls a JPEG.

## Errors
- A stage failure is shown in the UI with the stage name; the pipeline keeps running.
- Translator failure: the subtitle event carries the error and the English line (empty
  Vietnamese), and the line is not spoken.
- Never drop a translated line silently: it is either spoken or logged as skipped.

## Testing
Unit-test the pipeline with fake stages (fake source from image files, fake OCR/translator/
synthesizer). One slow test per real model. Manual: play a real game scene.

## Source layout (`src/lumi/`)
| Folder | What is in it |
|---|---|
| `screen/` | the captured picture, regions, the lines read from them |
| `ocr/` | engines, line finding, readings over time, text work (`modules/ocr.md`) |
| `listen/` | the sound of one window turned into lines (`modules/audio-input.md`) |
| `translate/` | translators, providers, the local model, cache, glossary |
| `speech/`, `speech/remote/` | speaking on this PC; through a speech server |
| `overlay/` | the subtitle over the game |
| `routes/` | the HTTP API |

The frame of the application stays at the top: start-up, `api.py`, `pipeline.py`, events, profiles, languages,
components, `watch.py` (screen or sound). `speech_server_cli.py` stays there too: installed Linux servers run it by that name.
