# Manual regions and hotkeys

Status: implemented. Code: `src/lumi/screen/manual_scan.py`, `hotkeys.py`, `overlay/overlay_marker.py`, `screen/ocr_source.py` (`scan`), `screen/regions.py` (`mode`).

A region has a mode: `auto` (read all the time while watching) or `manual` (read only on a hotkey).
Manual regions suit help or tutorial boxes that appear when the player asks, between dialogue lines.

## Behaviour
- Hotkeys act only while watching (after "Bắt đầu"); the capture session keeps running.
- Cycle key: with no frame on screen it frames the chosen region again (no move); while a frame is up
  (1.5 s after a press, or during a scan) it selects the next manual region, the first one when none was
  chosen yet. The frame is blue, with the region name on a tab. The choice survives a profile reload if the region still exists.
- Scan key: reads the selected region (the first manual one if none was chosen) for N seconds
  (`seconds`, 2-15, default 4), always the full N seconds. The frame is green while it reads.
- During a scan only the scanned region is read; auto regions rest, then wake when it ends.
- A scan forgets what the region read before, so a static picture is read once it settles,
  and scanning the same text again reads it again.
- A manual region is never read outside a scan.

## Settings
`data/hotkeys.json` (per machine): `cycle` default `Ctrl+Alt+[`, `scan` default `Ctrl+Alt+]`, `seconds`.
Empty text switches a key off. Spelling is made canonical (`alt+ctrl+q` -> `Ctrl+Alt+Q`). A combination
needs a modifier, except function keys; the two keys must differ. `GET/PUT /api/hotkeys` returns
`{cycle, scan, seconds, errors}`; `errors` holds a per-key problem such as "Another program already uses
this key combination." (the save still happens). The UI records a combination when the box is focused.

## Parts
- `hotkeys.py`: `parse_hotkey`, `normalize_hotkey`, `HotkeyConfig`, `WindowsHotkeys` (own thread and
  message loop, `RegisterHotKey` with no auto-repeat; `apply(bindings)` returns the problem per key).
- `screen/manual_scan.py`: `ManualScan` keeps the manual region names, the choice and runs the two actions.
- `overlay/overlay_marker.py`: `RegionMarker` draws the frame in its own click-through window.
- Overlay and marker windows are excluded from screen capture (`WDA_EXCLUDEFROMCAPTURE`), so the OCR
  never reads Lumi's own drawing, even when the whole monitor is captured.

## Tests
`tests/test_manual_regions.py` (parsing, config, cycle/scan logic, marker, API; the tests never register
real keys: `tests/conftest.py` swaps in a fake); `tests/test_ocr_source.py` (scan behaviour). The real
key registration, a busy key and the marker were checked by hand.

## Open
- Game controller buttons (back paddles) are not read; map them to the keyboard combination with the
  controller's own software, or add gamepad reading later.
