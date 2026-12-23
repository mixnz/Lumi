# Architecture

Status: design drafted 2026-12-23.

```
 [Source]        [Stabilize]     [OCR]        [Translate]       [Output]
 monitor/window  crop region     image->text  EN -> VI          subtitle -> UI (at once)
 (frames)  --->  change + wait ->  clean +  -> (LLM / MT /  ---> speech queue -> TTS -> player
                 until text      dedupe       cloud)
                 is stable
 manual text (tests) ------------------------^
 later: audio -> VAD -> STT ------------------^   (same pipeline from "text" on)
```

- `system.md` — stages, Protocols, deployment modes, events to the UI
- `api.md` — HTTP routes, WebSocket events, settings
- `ui.md` — web UI screens and flow
