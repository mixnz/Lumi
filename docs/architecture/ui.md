# UI

Status: the whole page is React (Vite + TypeScript, `frontend/`) served by FastAPI; `src/lumi/web/` holds only
`index.html` and `app.css`. Dark theme kept from the earlier plain page.

## How the page is built
- `index.html` is a skeleton of `<div data-island="sidebar|topbar|banner|main|dock">`; the marker
  `<!--ISLANDS-->` is replaced by `api.render_index` with the script tag: the built bundle
  `/static/react/islands.js` (output of `npm run build`, git-ignored, shipped in the package), or, with
  `LUMI_DEV=1`, the Vite dev server at `http://127.0.0.1:5173` (hot reload). A missing bundle shows a message.
  `/static` is served with `Cache-Control: no-cache`. `[data-island]` is `display: contents`, so the element a
  part renders is the one the layout styles.
- `frontend/src/main.tsx` mounts the five parts, then calls `startPageController()`.
- Layers: `components/ui/` (small reusable pieces that reuse the global CSS classes), `features/<name>/` (a card or
  part with its hook and sub-components), `hooks/`, `lib/` (`api`, one shared `/ws` stream, API types, helpers).
- Tests: Vitest + Testing Library next to the code (`*.test.ts(x)`). `npm ci --ignore-scripts` (lock file, no
  install scripts) keeps the supply chain small. Node is needed only to change the page.

## How the parts talk
- **Command events.** A part asks for something with `announce("<name>")` (`lib/appEvents.ts`, a `lumi:<name>`
  window event): `open-settings`, `open-profile` ({id?, regions?}), `open-sub`, `profile-add|copy|delete|saved`,
  `run-toggle`, `engines-changed`, `components-changed`. `features/page/pageController.ts` is the one listener that
  does the work (switch, create, copy, delete a profile, Start / Stop); the cards listen to the `*-changed` ones.
- **Page state.** What several parts need (`view`, `sub` tab, Start capture) lives in `lib/pageState.ts`;
  `setPageState` also sends `lumi:view-changed|sub-changed|capture-changed`, read with `usePageState`, so a part
  that mounts late still starts right. Other events from the controller: `profile-changed`, `profile-message`,
  `watch-changed`.
- **Capture state.** `features/regions/captureController.ts` (one instance, read with `useCapture`) owns the source
  list, the still picture, "Chụp thêm ảnh" (live), the regions and the Start / Stop work.
- Parts read the API themselves (watch every 3 s, translators and checklist facts every 2 s); the dock and the
  badges listen to the `/ws` stream (`subtitle`, `skipped`, `speech`, `engine`).

## Parts
- `features/shell/`: sidebar (profiles, settings entry), top bar (Start/Stop and six badges), start checklist,
  profile head (name, tabs, notes). `features/dock/`: subtitle, quick test, history drawer.
- `features/page/MainView.tsx`: the profile view (head, region editor, glossary/advanced forms) and the settings
  view (the cards below). Both stay mounted; the other is `hidden`.
- `features/profile/`: the glossary and advanced forms keep a draft and save it on top of a freshly read profile
  (regions and source are saved elsewhere). `features/regions/`: the region editor (`geometry.ts` is pure and tested).
- Cards: `voice`, `speechServer`, `ducking`, `hotkeys`, `overlay`, `cache`, `components`, `engines`.

## Layout: sidebar + top bar + dock
- **Sidebar (left, always visible).** One entry per profile (a game or app; a green dot marks the one that
  is reading), "+ Thêm" to create one, and "Thiết lập" at the bottom for the general settings. Under 900 px
  wide it becomes a strip on top.
- **Top bar (always visible).** One button "Bắt đầu / Dừng" (captures the profile's source, then reads it;
  stopping ends both; with no region it asks for one first), reading and capture badges, and badges for the
  voice, the translation engine, the speech queue and the connection (voice and engine open Settings).
- **Banner.** "Cần làm trước khi dùng" (voice loaded, translation engine chosen, a region drawn); gone when done.
- **Dock (bottom, always visible).** The current Vietnamese subtitle with the English line, and a button that
  opens a drawer with the quick-test box and the history.
- **Profile view** (main area), three sub-sections: *Vùng đọc* (two columns: the picture of the source fills the left; the right panel holds, top to bottom, the "Chụp thêm ảnh" button, the source picker and one two-line card per region; the picture is taken by itself when the tab opens or the source changes, "Chụp thêm ảnh" refreshes it continuously, as "Hủy", until a drag on the picture ends, then it holds still; below 1000 px the panel goes under the picture), *Từ điển* (never-translate words, fixed
  glossary), *Nâng cao* (name, provider and model, context, scan and settle times, Copy, Delete).
- **Settings view.** Voice (and the "lower other programs while speaking" switch and level), optional components, translation cache (count and clear), and the translators table: one row per saved API key and per installed
  model of this PC, each with its own "Dịch" and "Cache" ticks (models of this PC also have On/Off for their
  server); below it the form that adds a key or server address.

## Regions on the preview
Drag on empty space to draw a region. Click a region to select it; drag its body to move it, an edge or a
corner to resize it (the cursor shows which); Delete removes the selected one. Every change saves the list
at once. The picture is as wide as its column (the page scrolls when it is taller than the window).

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
installed, else Windows OCR). Names, action and engine are edited in the region cards (line 1: name, mode select "Tự động"/"Bấm phím" and Xóa; line 2: action, OCR engine and Thử OCR, with the result below); position and size are changed on the preview
(see above). Every change saves the whole list at once; a rejected save reloads
the saved list and shows the reason. The picture is a still: nothing is streamed to the page.

## Flow
Pick the profile -> pick source (a picture is taken) -> drag one or more regions -> Test OCR -> Start. While running, the picture stays as it was until "Chụp thêm ảnh" is pressed.

## Notes
- Microphone/capture permissions are not needed for OCR phase.
- Regions are saved at once in the active profile.
- Section "Engines": one row per translation provider with status, API key (password field; a
  saved key shows only as "saved"), model, address, Save / Test / Remove, and the application
  default (primary + fallback). Provider lists elsewhere show configured engines only; the
  region OCR list shows installed engines only (`web/engines.js`).
- Header: profile picker with New / Copy / Delete. Section "profile settings": name,
  never-translate words (one per line), glossary (`English = Vietnamese` per line), translator
  provider and model, context lines, scan interval, settle time (`features/profile/`).
- "Start reading the screen" turns on the OCR source for the captured source; a badge shows
  whether it runs and any OCR error.
- Settings also has a card for the two hotkeys of the manual regions: focus a box and press the combination (Backspace clears, Escape cancels), plus the scan seconds.
- The in-game subtitle is a separate transparent window (`modules/overlay.md`), switched on in Settings ("Phụ đề đè lên màn hình").
