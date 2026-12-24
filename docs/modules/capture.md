# Capture

Status: sources, frame grabber, regions, preview, change detection and the OCR source are
implemented (code in `src/lumi/capture/`, `screen/capture_service.py`, `screen/regions.py`, `screen/ocr_source.py`,
`ocr/image/tracker.py`).

## Sources
A source is a monitor or an app window. The list shows both. Method: Windows Graphics
Capture (WGC). It captures windowed and borderless windows, even when covered. It does not
promise exclusive fullscreen (use windowed/borderless). The Python binding is
`windows-capture` (verified below). Minimized windows are listed too (marked "đang thu nhỏ", with their restored size); they send no frames until opened again. Windows the system hides (cloaked) are not listed.

## Verified in M0 (`windows-capture` 2.0.1, Windows Graphics Capture)
- Monitor capture works (4K, ~30-47 frames/s); window capture works by `window_hwnd`.
- A window only sends a frame when its content changes (a static window gave 1 frame in 2 s):
  keep the latest frame and read from that; do not wait for the next frame.
- The captured window frame includes the title bar and borders (a 900x500 client area came
  as a 904x560 frame, client origin at (2, 58)). The client crop is
  `ClientToScreen(0,0) - DwmExtendedFrameBounds.topleft` as origin, `GetClientRect` as size.
  Ratios apply to that crop, which is what makes windowed and borderless match.
- The process must be per-monitor DPI aware (`SetProcessDpiAwareness(2)`), otherwise Win32
  rectangles are in scaled units and do not match the frame pixels.
- Monitor ids follow the order Windows enumerates monitors and match the library's
  `monitor_index`; checked with one monitor only.
- Not tested: exclusive fullscreen, windows on a second monitor with a different scale.

## Content area and ratios
- Frames are the **client area** of a window (no title bar or borders), or the whole monitor.
- Source ids: `monitor:<index>` (1-based) and `window:<hwnd>`.
- Window resized or switched to borderless: same ratios, new pixel size. Different aspect
  ratio (e.g. 21:9 vs 16:9) can shift UI anchored to the screen edge; the user redraws the
  region then.

## Regions
- The frame is captured once and cropped once per region; only regions whose crop changed are
  OCR-ed (M3). The whole frame is always copied to the CPU (BGRA as it arrives, about 6 ms at 4K;
  converting all of it to RGB took 24 ms), so throttle the capture rate instead of trying to capture a
  sub-region: a still window sends no new frame to take another area from.
- A region: `name` (1-40 chars, unique, case-insensitive), `x, y, w, h` ratios 0..1 of the
  frame (`w` and `h` at least 0.005, `x + w <= 1`, `y + h <= 1`), `action` (`speak`: subtitle
  and speech; `subtitle`: subtitle only), `engine` (`rapidocr` default, or `windows`; see `ocr.md`).
  At most 10 regions. Pixel crop = ratios * frame size, rounded to whole pixels, never empty.
- Regions belong to the active profile (`modules/profiles.md`).
- Several regions that change together are queued in list order (the list order is the
  priority).

## Change detection and stabilization (`ocr/image/tracker.py`, `screen/ocr_source.py`)
`OcrSource` is a thread that, every `poll_ms` (default 200; `fast_poll_ms`, default 75, while a region holds real text, back to
`poll_ms` after a blank read), crops each region from the latest
frame and feeds a per-region `RegionTracker`:
1. Fingerprint of the crop: the minimum of R, G, B per pixel (light text stays, coloured scenery
   drops), averaged into 128x32 cells; the region changed when at least 4 cells moved by more
   than 24 levels.
2. After a change it waits until the crop stays unchanged for `stable_ms` (default 350), so
   typed-out or fading text is not read half way, then reads it once. Unchanged here is stricter:
   fewer than 4 cells more than 8 levels away from the picture the still period started with, so a
   slow fade-in adds up instead of looking still from one look to the next.
3. Scenery that never settles is read every 1.5 s anyway; the dedupe step drops repeats. When such
   a forced read is followed by a still picture, a small difference (8 levels) is enough to read
   again, so the end of a long fade is not missed.
4. The read goes through consensus and dedupe (`modules/ocr-text.md`); a new line is submitted to the
   pipeline with the region's action (speak or subtitle only) and name.
An engine error is shown in the page and does not stop the other regions.

## Frame grabber and preview
- `FrameGrabber`: `start(source_id)`, `stop()`, `latest() -> Frame | None` (the content area plus a
  timestamp). The Windows implementation copies each frame (the library reuses its buffer) at most
  every 100 ms and keeps only the latest.
- `Frame` keeps the pixels as they arrived and converts only what is asked: `rgb_of(box)` for a read
  (`reader.reading_area`: the region and its jitter), `rgb` for the whole picture (preview), `channels`
  for the change fingerprint, which ignores channel order.
- When the captured window is closed the grabber drops the source and its frame; while reading, the watch
  status then carries an error. A window opened again is a new source and must be chosen again.
- Preview: `GET /api/capture/preview` returns the latest frame as a JPEG downscaled to at most
  1280 px wide (the live frame, else the picture kept by `CaptureService.snapshot`). The page fetches it
  only on demand, never in a loop. Region editing works on that image in ratios, so the downscale
  does not matter. `snapshot` captures the source just long enough for one frame and releases it;
  stopping a live capture also keeps its last frame.

## Tests
`ImageFileGrabber` (stills served as frames) drives the service, API and OCR-source tests;
`RegionTracker` has table tests with synthetic crops. The geometry
(client crop, ratio to pixels) is pure code with table tests. Real capture has slow tests
(monitor frame, window client area, closed window) and is otherwise checked manually.
