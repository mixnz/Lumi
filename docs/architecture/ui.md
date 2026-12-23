# UI

Status: sidebar layout built. Plain HTML/JS/CSS served by FastAPI, with parts being moved one by one to React
(Vite + TypeScript, `frontend/`). Done: every card of the general settings page (voice, speech server, ducking, hotkeys, overlay, cache,
components, translators).

## React parts ("islands")
- The Python page is the host. `index.html` holds `<div data-island="voice|speech-server|ducking">`; the
  marker `<!--ISLANDS-->` is replaced by `api.render_index` with the script tags: the built bundle
  `/static/react/islands.js` (output of `npm run build`, git-ignored, shipped in the package), or, with
  `LUMI_DEV=1`, the Vite dev server at `http://127.0.0.1:5173` (hot reload). A missing bundle shows a message.
- `frontend/src/main.tsx` mounts each island. Layers: `components/ui/` (small reusable pieces that reuse the
  global CSS classes, so the dark theme is unchanged), `features/<name>/` (a card, its hook and sub-components),
  `hooks/`, `lib/` (`api`, one shared `/ws` stream, API types).
- Tests: Vitest + Testing Library next to the code (`*.test.tsx`). `npm ci --ignore-scripts` (lock file, no
  install scripts) keeps the supply chain small. Node is needed only to change the page.
- A React part tells the plain-JS page that something changed with `lib/appEvents.ts`
  (`lumi:engines-changed`, `lumi:components-changed`); `profiles.js` listens (provider select, top-bar count,
  OCR engine list). `/static` is served with `Cache-Control: no-cache` so a new page never meets old scripts.
- The profile view's "Từ điển" and "Nâng cao" tabs are a React part (`features/profile/`): a draft of the form,
  saved on top of a freshly read profile (regions and source are saved elsewhere). The page tells it which tab is
  open (`lumi:sub-changed`) and when the active profile changed (`lumi:profile-changed`); it asks the page to
  reload after a save (`lumi:profile-saved`) and to copy or delete the profile (`lumi:profile-copy`,
  `lumi:profile-delete`; the page asks for the name or confirms).
- The sidebar (profile list, settings entry), the top bar (Start/Stop and the six badges) and the start checklist
  are React parts (`features/shell/`). They read the API themselves (watch status every 3 s, translators and
  checklist facts every 2 s) and ask the page to act with events (`lumi:open-settings`, `lumi:open-profile`,
  `lumi:profile-add`, `lumi:run-toggle`). What only the page knows is kept in `window.lumiPage` (`view`,
  `capture`; `lib/pageState.ts`) and announced with `lumi:view-changed`, `lumi:capture-changed`,
  `lumi:watch-changed`, so a part that mounts late still starts right.
- The dock (current subtitle, quick test box, history drawer) and the profile head (name, tabs, notes) are React
  parts (`features/dock/`, `features/shell/ProfileHead.tsx`). The dock listens to the `subtitle` and `skipped`
  stream events itself; the head asks the page to open a tab (`lumi:open-sub`) and shows notes the page sends
  (`lumi:profile-message`). `app.js` now only holds `$` and `showMessage`.
- Still plain JS: the regions editor and capture (preview, canvas, source list). It is the last part to move.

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
  provider and model, context lines, scan interval, settle time (`web/profiles.js`).
- "Start reading the screen" turns on the OCR source for the captured source; a badge shows
  whether it runs and any OCR error.
- Settings also has a card for the two hotkeys of the manual regions: focus a box and press the combination (Backspace clears, Escape cancels), plus the scan seconds.
- The in-game subtitle is a separate transparent window (`modules/overlay.md`), switched on in Settings ("Phụ đề đè lên màn hình").
