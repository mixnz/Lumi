# UI

Status: built 2026-12-24.

## How the page is built
- `index.html` is an empty `<div id="app">`; the marker `<!--SCRIPTS-->` is replaced by `web_page.render_index`
  with the built bundle `/static/react/page.js` (output of `npm run build`, git-ignored, shipped in the package),
  or, with `LUMI_DEV=1`, the Vite dev server. `/static` is served with `Cache-Control: no-cache`.
- Layers: `components/ui/` (small reusable pieces), `features/<name>/` (a part with its hook), `hooks/`, `lib/`.
- Tests: Vitest + Testing Library next to the code. `npm ci --ignore-scripts`.

## How the parts talk
- **Actions** are plain functions of `features/page/pageController.ts`.
- **Page state** (`lib/pageState.ts`): view, tab, Start capture, `profileVersion`, note.
- **Server state** (`lib/serverState.ts`): the last `state` event of `/ws`; nothing polls (except component
  progress). Parts read the API again when `revision` changes.
- **Capture state** (`features/regions/captureController.ts`): sources, picture, live refresh, regions, Start/Stop.

## Goals
Easy for a non-technical user: nothing unexplained, little scrolling, little text, one look everywhere.
Non-goals: new features, pipeline or API changes, a light theme, a phone layout.

## Rules for every screen
- Plain CSS with variables for colours, spacing (4/8/12/16/24), radius 8; no UI library or new dependency.
- Every button, input and select is 36 px high and comes from `components/ui/`; no unstyled control, and no
  page-specific input styles. Labels sit above their control, or left in a settings row.
- Buttons: primary, secondary, ghost, danger. Icons: inline SVG, one style (no text glyphs).
- On/off is a switch; a choice of two is a segmented control.
- Long explanations go behind a "?" that works with mouse and keyboard. Clickable things are real buttons.
- Words for users: "mô hình dịch" (not "engine"), "Đọc thử" (not "Test OCR").
- Autosave everywhere (on change; text and numbers on blur or Enter, the error shown next to the field).
  Only the glossary and saved keys/servers have a "Lưu" button.

## Frame: header + main + dock (no sidebar, no banner)
- **Header:** logo; profile menu (switch, a dot on the one being read, Thêm, Đổi tên, Nhân bản, Xóa with a
  confirm; name asked with the browser prompt); status; "Giọng" chip (profile, "Chưa nạp", "Đang nạp…",
  "Lỗi"); "Dịch" chip (row name, "N mô hình", "Chưa chọn"); settings button; Bắt đầu / Dừng (stays enabled).
- **Status** is one sentence, first match wins: connection lost > OCR or voice error > while reading: waiting for a frame or
  "Đang đọc màn hình" > "Còn N việc cần làm" > waiting for a frame > "Sẵn sàng". Clicking it lists the setup steps (`steps.ts`) with
  a button to the right place, and the full error text.
- **Dock:** one compact row: translation and English line (error in red); the speech queue while speaking;
  "Lịch sử và thử câu" opens a drawer with the quick test and history.

## Profile view: tabs Vùng đọc, Từ điển, Tùy chỉnh
Profile notes and the provider warning show as one line under the tabs.

### Vùng đọc
- Toolbar over the picture: source picker, refresh sources, "Làm mới ảnh" ("Dừng" while live, stops after a drag).
- The picture fits the free width and height (no page scroll at 1280x720 and up); the drawing canvas matches the
  picture's rectangle exactly, so region ratios stay right.
- Right panel 288 px: numbered, coloured buttons for the regions, then the form of the selected one only: Tên
  vùng, Khi nào đọc (Tự động / Khi bấm phím, shows the key), Kết quả, Bộ đọc chữ, Đọc thử + result, Xóa.
- Clicking a box or its number selects it; drawing a new one selects it. The first region is selected on load; after a delete none is.
- Xóa and the Delete key remove at once and show "Hoàn tác" for 6 s; undo restores place and order (a clashing
  name is renumbered; hidden when 10 regions exist). No regions: the panel says to drag on the picture.
- Below 1000 px the panel goes under the picture and the page scrolls.

### Từ điển
Two text areas side by side, one "Lưu từ điển". Switching profile with unsaved text asks first.

### Tùy chỉnh
Language, translator provider and model for this profile
("Theo thiết lập chung" by default), and a folded
"Tinh chỉnh tốc độ đọc" (context, scan, settle, fast scan). Autosaves these fields only: it must never save the
unsaved glossary text.

## Settings view: "back to profile" + four tabs
- **Dịch:** one row per translator, everything needed to compare rows is on the row: switch "Dịch" (translates),
  name, provider · model (or the default one) · end of the key · address, switch "Cache" (remembers its
  translations), Thử, Sửa (name, model, key, address, Lưu, Xóa). A model of this PC has no "Sửa"; it says it uses
  the GPU and the game's VRAM, shows its server state and has Bật / Tắt / Chạy lại, separate from "Dịch" (a
  server can run without translating, to try it); Thử is disabled unless it runs. Under the rows: how many are
  translating (in turn). "Thêm mô hình" is a dialog (model and address folded). Below: cache count and "Xóa bộ
  nhớ…" with a confirm.
- **Giọng đọc:** voice select + Nạp giọng with state; speech server row ("Ghép cặp…" dialog with search,
  address, code; paired: name, state, Kiểm tra, Bỏ ghép cặp); lower-other-apps switch and level.
- **Chung:** overlay switch (its numbers show only when on); hotkeys and scan seconds; developer mode.
- **Tải thêm:** one row per component: title, short description, size, state or progress, button; errors inline.
- A missing component needed by a choice elsewhere links to this tab.

## Interfaces
- `components/ui/`: `Button({variant?: "primary"|"secondary"|"ghost"|"danger"; icon?: IconName})`,
  `Icon({name: IconName})`, `Switch({checked; label; disabled?; onChange(checked)})` (role `switch`),
  `Segmented({label; value; options; onChange(value)})` (radio group), `Field({label; error?})`,
  `Help({text})`, `Dialog({title; onClose})`, `Menu({label; children})`, `SettingRow({label; description?; help?})`.
  Menu, Help and Dialog close on Escape; Menu and Help also on an outside click.
- `features/shell/status.ts`: `pageStatus(input: {connected: boolean | null; watch: WatchStatus; engineError:
  string | null; pending: number | null; capture: CaptureView | null}): {text; tone: "ok"|"warn"|"bad"|"live"|""; detail?}`.
  `null` = not known yet ("Đang kết nối…"). `useStartSteps(): StartStep[] | null`; step actions are
  `open-voice`, `open-extra`, `open-translate`, `open-regions`.
- `pageController`: `showSettingsView(tab?: SettingsTab)`, `renameProfile()`; `createProfile` and
  `switchProfile` ask first while `pageState().glossaryDirty`.
- `pageState`: `sub: "regions"|"glossary"|"custom"`, `settingsTab: "translate"|"voice"|"screen"|"extra"`,
  `glossaryDirty: boolean`.
- `captureController`: state `removed: {region; index} | null`; `removeRegion(i)` sets it, `undoRemove()`,
  `dismissUndo()`; loading another profile's regions clears it and selects region 0 (or -1 when none).
- `profile/draft.ts`: `applyGlossary(saved, draft)` and `customPatch(key, value)` each change only their own
  fields. Autosaves run one after another, each on a freshly read copy of the profile that was shown when asked.
- The picture: the stage is a CSS size container; the picture box has the image's aspect ratio and width
  `min(100cqw, 100cqh * ratio)`; image and canvas both fill it.

## Required tests
- Status: each sentence and the priority order, including "not known yet".
- Profile menu: switch, create, rename, copy, delete with confirm; unsaved glossary asks before switching.
- Regions: form of the selected one only; numbers select; undo restores place; undo gone after a profile
  change; renumbered name on clash; no undo when 10 regions exist.
- Autosave: an invalid number sends nothing and shows the reason at the field; two quick changes are both
  saved; saving custom fields or reloading the same profile keeps unsaved glossary text.
- Translator rows: model and key end visible; "Cache" switches on the row. Local model: "Dịch" only sends
  `PUT {enabled}`; Bật = `POST`, Tắt = `DELETE`; a failed server offers "Chạy lại".
- Checked in a real browser (1440x900, 1280x720, 960x720): no unstyled control, equal control heights, canvas
  rectangle equals image rectangle, long names and 10 regions do not overflow.

## Regions on the preview
Drag on empty space to draw; click to select; drag the body to move, an edge or corner to resize. Every change
saves the list at once; a rejected save reloads the saved list and shows the reason. The picture is a still.
The in-game subtitle is a separate window (`modules/overlay.md`).
