# Overlay

Status: implemented (`overlay/overlay_model.py`, `overlay/overlay_render.py`, `overlay/overlay_window.py`, `overlay/overlay.py`, `overlay/overlay_config.py`).

The in-game subtitle: each new Vietnamese line is drawn in a transparent, click-through window that
stays on top, near the region it was read from. Works with a game in windowed or borderless mode;
exclusive fullscreen hides it. Off by default.

## Behaviour
- Only the Vietnamese text. Lines with an error are not shown. Regions with the "subtitle" action
  show too (they are not spoken).
- Per region a stack of lines, the newest at the bottom. A new line fades in while rising a few
  pixels and pushes the older ones up (slide 0.25 s). At most 3 lines show per region (fixed, not a setting): more wait in a queue
  and appear one by one as shown lines fade out, so none is dropped; a waiting line's hold time starts when
  it appears (its audio report, if it came earlier, is kept). Only the hide time below ends a line (fade 0.45 s).
- A line appears as soon as it is translated. A line that is also read aloud stays until its audio is
  done: it waits for its turn (up to 30 s if no report ever comes), from the moment its audio starts it
  lasts the audio length plus 5 s at most, and 2 s after the audio ends it fades out. A line that could
  not be spoken hides after 5 s. A subtitle-only line (not spoken) hides after `2.5 s + 0.06 s per
  character` (at most 12 s). Lines hide on their own, so the older one usually goes first and the last
  one stays alone; if a newer line ends first, the older one slides down.
- The speech queue reports each line (`on_line(text, "started", seconds)`, `"finished"`) and a skipped
  line goes through the skipped event; they are matched to the shown line by its text, oldest first.
- Placement: just above the scanned region (older lines rise away from it, never over it); below
  it when there is no room above; centred on the region, at least 40% of the captured area wide,
  kept inside the area. A line wraps to at most six rows (cut with "…").
- Region boxes become screen pixels from the capture source: a monitor is the whole monitor, a
  window is its content area, read again for every frame so a moved window is followed.

## Parts
- `overlay_model.OverlayModel`: stacks, timing and animation as pure arithmetic (time is passed in).
  `frame(now)` gives the rows to draw; `busy(now)` and `next_deadline(now)` say when to draw again.
- `overlay_render.LineRenderer`: Pillow draws each line (rounded dark box, white text with outline,
  Segoe UI for the Vietnamese letters) and keeps the drawn lines, so a moving or fading line is not
  drawn again every frame; `place_box` and `box_width` do the placement.
- `overlay_window.LayeredWindow`: ctypes window (`WS_EX_LAYERED|TRANSPARENT|TOPMOST|NOACTIVATE`)
  fed with a premultiplied bitmap through `UpdateLayeredWindow`. Used from one thread only.
- `overlay.SubtitleOverlay`: the worker thread; `show(region, text)` from any thread. It draws about
  30 frames a second only while something moves and sleeps until the next hide time otherwise.
  The window is created lazily; a failure is logged once and the overlay stays off.
- `CaptureService.screen_boxes(region_name)` returns the region and area boxes in screen pixels.
- `api.py` shows each `SubtitleEvent` through the overlay as well as the page, and passes the speech
  queue's reports and skipped lines on to it.

## Developer mode (`developer.py`, `data/developer.json`, `GET/PUT /api/developer`)
Off by default; the switch is in the general settings tab ("Chung"). While on, the overlay shows the
English line, the Vietnamese line and, for a line read by OCR, the engine's confidence (if it has
one) and the dictionary score, and the read log is written (`ocr-text.md`, Read log).

## Settings (`data/overlay.json`, `GET/PUT /api/overlay`)
`enabled` (false), `font_size` 14-72 (28), `background` 0-100 percent (70),
`offset` -50..50 percent of the captured height to raise the subtitle (negative lowers it; 0); changes
apply to the next line. Per machine, not per profile.

The overlay window is excluded from screen capture, so a captured monitor never feeds it back to the OCR.

## Tests
`tests/test_overlay_model.py` (timing, push-up, eviction, independent hiding, slide down);
`tests/test_overlay.py` (settings, service with a fake window, wrapping, placement, API, screen
boxes). The real window is checked by hand: it shows over other windows and fades as described.
