# UI

Status: M2 built: source picker, preview, multi-region editor and Test OCR (`web/capture.js`);
the settings area is not built yet. Plain HTML/JS/CSS served by FastAPI, no framework
(same approach as the earlier TTS prototype's page).

## Screens (one page, three areas)
1. **Source and regions.** Source dropdown (monitors and app windows, with refresh) and
   Start/Stop capture. Live preview of the source. The user drags rectangles on the preview
   (canvas); each is saved as ratios. A list under the preview has one row per region: name,
   action (subtitle + speech, or subtitle only), OCR engine, "Test OCR" (shows the text read
   from that region right now) and delete. At most 10 regions.
2. **Live view.** Current Vietnamese subtitle (large), the English line under it, a speech
   status line (speaking / queue length / speed). Start and Stop buttons.
3. **Settings.** Translator backend (URL, model, key), glossary editor, voice, speed rules
   (when to speed up, cap), OCR engine, output audio device, stage placement (local/remote).
   A history list of recent lines (English, Vietnamese, spoken or skipped).

## Components section
A table of the optional downloads (`ops/build.md`): title and description, size, state, and one
button (download and install, retry, or remove). It polls once a second while something installs
and reloads the OCR engine list when done. The section is hidden when there are no components.

## Region editor behaviour (M2)
Dragging on the preview adds a region (named `Vùng N`, action speak, engine RapidOCR when its component is
installed, else Windows OCR). Names, action and engine are edited in the table; a region's size is changed by
deleting and redrawing it. Every change saves the whole list at once; a rejected save reloads
the saved list and shows the reason. The preview refreshes about three times a second.

## Flow
Pick source -> Start capture -> drag one or more regions -> Test OCR -> Start. While running, the preview keeps updating
at a low rate so the user can see what is captured.

## Notes
- Microphone/capture permissions are not needed for OCR phase.
- Regions are saved at once in the active profile.
- Section "Engines": one row per translation provider with status, API key (password field; a
  saved key shows only as "saved"), model, address, Save / Test / Remove, and the application
  default (primary + fallback). Provider lists elsewhere show configured engines only; the
  region OCR list shows installed engines only (`web/engines.js`).
- Header: profile picker with New / Copy / Delete. Section "profile settings": name,
  never-translate words (one per line), glossary (`English = Vietnamese` per line), translator
  provider and model, context lines, scan interval, settle time (`web/profiles.js`).
- "Start reading the screen" turns on the OCR source for the captured source; a badge shows
  whether it runs and any OCR error.
- The in-game overlay is a later, separate transparent window; not in phase 1.
