# UI

Status: sidebar layout built (profiles, general settings, always-visible start button and subtitle). Plain HTML/JS/CSS served by FastAPI, no framework
(same approach as the earlier TTS prototype's page).

## Layout: sidebar + top bar + dock (`web/index.html`, `nav.js`)
- **Sidebar (left, always visible).** One entry per profile (a game or app; a green dot marks the one that
  is reading), "+ Thêm" to create one, and "Thiết lập" at the bottom for the general settings. Under 900 px
  wide it becomes a strip on top.
- **Top bar (always visible).** One button "Bắt đầu / Dừng" (captures the profile's source, then reads it;
  stopping ends both; with no region it asks for one first), reading and capture badges, and badges for the
  voice, the translation engine, the speech queue and the connection (voice and engine open Settings).
- **Banner.** "Cần làm trước khi dùng" (voice loaded, translation engine chosen, a region drawn); gone when done.
- **Dock (bottom, always visible).** The current Vietnamese subtitle with the English line, and a button that
  opens a drawer with the quick-test box and the history.
- **Profile view** (main area), three sub-sections: *Vùng đọc* (source picker, "Xem trước" to preview without
  reading, the preview with the regions, one row per region), *Từ điển* (never-translate words, fixed
  glossary), *Nâng cao* (name, provider and model, context, scan and settle times, Copy, Delete).
- **Settings view.** Voice (and the "lower other programs while speaking" switch and level), optional components, translation cache (count and clear), and the translators table: one row per saved API key and per installed
  model of this PC, each with its own "Dịch" and "Cache" ticks (models of this PC also have On/Off for their
  server); below it the form that adds a key or server address.

## Regions on the preview
Drag on empty space to draw a region. Click a region to select it; drag its body to move it, an edge or a
corner to resize it (the cursor shows which); Delete removes the selected one. Every change saves the list
at once. The preview is at most the window height minus the chrome, so the page does not scroll for it.

## Components section
A table of the optional downloads (`ops/build.md`): title and description, size, state, and one
button (download and install, retry, or remove). It polls once a second while something installs
and reloads the OCR engine list when done. A component that needs another one (a translation model
needs the llama.cpp server) installs it first and shows the total size.

## Translators table
One row per saved key (label, provider, model, key, address; Save, Test, Delete) and one per installed model
of this PC (state badge and On/Off for its server; Test). The "Dịch" tick puts a row in the rotation, the
"Cache" tick makes it remember its answers. Several models of this PC can run together. The banner and the
top-bar badge count the rows ticked "Dịch".

## Region editor behaviour (M2)
Dragging on the preview adds a region (named `Vùng N`, action speak, engine RapidOCR when its component is
installed, else Windows OCR). Names, action and engine are edited in the table; position and size are changed on the preview
(see above). Every change saves the whole list at once; a rejected save reloads
the saved list and shows the reason. The preview refreshes about three times a second.

## Flow
Pick the profile -> pick source -> Preview -> drag one or more regions -> Test OCR -> Start. While running, the preview keeps updating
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
- The in-game subtitle is a separate transparent window (`modules/overlay.md`), switched on in Settings ("Phụ đề đè lên màn hình").
