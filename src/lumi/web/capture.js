"use strict";
// Source picker, still picture and the multi-region editor. Uses `$` from app.js.

const REGION_COLORS = ["#7cc4ff", "#ffb74d", "#81c995", "#f48fb1", "#ce93d8", "#fff176", "#80cbc4", "#ff8a65", "#a5d6a7", "#90caf9"];
const MIN_DRAG_RATIO = 0.005;

let regions = [];
let engineAvailable = { windows: true, rapidocr: true };
let capturing = false;
let selectedIndex = -1;
let drag = null;
let ocrResults = {};

function api(path, options = {}) {
  const init = { ...options };
  if (options.body !== undefined) {
    init.method = options.method || "POST";
    init.headers = { "Content-Type": "application/json" };
    init.body = JSON.stringify(options.body);
  }
  return fetch(path, init);
}

async function errorText(response, fallback) {
  try {
    const data = await response.json();
    return typeof data.detail === "string" ? data.detail : fallback;
  } catch {
    return fallback;
  }
}

function regionsMessage(text) {
  $("regions-message").textContent = text || "";
}

/* ---------- sources and capture ---------- */

let sourceList = [];

// Windows get a new handle each run, so a profile remembers a window by its title.
function sourceKey(source) {
  return source.kind === "monitor" ? source.id : "window:" + source.title;
}

function selectSavedSource(saved) {
  if (!saved) return;
  const found = sourceList.find((s) => sourceKey(s) === saved)
    || sourceList.find((s) => s.kind === "window" && saved.startsWith("window:") && (s.title.includes(saved.slice(7)) || saved.slice(7).includes(s.title)));
  if (found) $("source-select").value = found.id;
}

async function loadSources() {
  const select = $("source-select");
  const previous = select.value;
  const response = await api("/api/sources");
  if (!response.ok) return regionsMessage(await errorText(response, "Không lấy được danh sách nguồn."));
  const data = await response.json();
  engineAvailable = data.engines;
  sourceList = data.sources;
  select.replaceChildren();
  for (const s of data.sources) {
    const label = (s.kind === "monitor" ? "Màn hình: " : "Cửa sổ: ") + s.title + " (" + s.width + "×" + s.height + ")" + (s.minimized ? " — đang thu nhỏ" : "");
    select.add(new Option(label, s.id));
  }
  if ([...select.options].some((o) => o.value === previous)) select.value = previous;
  renderRegions();
}

function showCaptureStatus(status, keepBadge = false) {
  capturing = status.running;
  const badge = $("capture-status");
  // The badge belongs to the Start button: it only says whether the source is being captured to be read.
  if (!keepBadge) {
    if (!status.running) setBadge(badge, "Chưa chụp", "");
    else if (!status.frame) setBadge(badge, "Đang chờ khung hình… (mở lại cửa sổ nếu đang thu nhỏ)", "");
    else setBadge(badge, "Đang chụp " + status.frame.width + "×" + status.frame.height, "ok");
  }
  $("source-select").disabled = status.running;
  $("preview-box").classList.toggle("live", !!status.frame);
  if (!status.frame) $("preview").removeAttribute("src");
}

// The picture is fetched on demand only: nothing streams while the app reads the screen.
function showPicture() {
  $("preview").src = "/api/capture/preview?t=" + Date.now();
}

// Start capturing the source (the app reads it from now on) and remember it in the profile.
async function startCapture() {
  regionsMessage("");
  const response = await api("/api/capture", { body: { source_id: $("source-select").value } });
  if (!response.ok) return regionsMessage(await errorText(response, "Không bắt đầu chụp được (mã lỗi " + response.status + ")."));
  showCaptureStatus(await response.json());
  const chosen = sourceList.find((s) => s.id === $("source-select").value);
  if (chosen) await saveProfileSource(sourceKey(chosen));
}

async function stopCapture() {
  showCaptureStatus(await (await api("/api/capture", { method: "DELETE" })).json());
}

// One still picture of the chosen source, for drawing regions and testing OCR.
let pictureSource = "";
async function takeSnapshot() {
  const id = $("source-select").value;
  const button = $("capture-snapshot");
  if (!id) return;
  regionsMessage("");
  button.disabled = true;
  const response = await api("/api/capture/snapshot", { body: { source_id: id } });
  button.disabled = false;
  if (!response.ok) {
    showCaptureStatus(await (await api("/api/capture")).json());
    return regionsMessage(await errorText(response, "Không chụp được ảnh (mã lỗi " + response.status + ")."));
  }
  pictureSource = id;
  showCaptureStatus(await response.json());
  showPicture();
  const chosen = sourceList.find((s) => s.id === id);
  if (chosen) await saveProfileSource(sourceKey(chosen));
}

// "Chụp thêm ảnh": the picture is refreshed continuously, so a region can be dragged over a moving
// scene; it freezes again as soon as a drag ends (or with "Hủy"). Nothing runs after that.
const LIVE_GAP_MS = 120;
let live = false;
let liveTimer = null;
let liveOwnsCapture = false;  // this mode started the capture, so it also stops it

function showLiveButton() {
  $("capture-snapshot").textContent = live ? "Hủy" : "Chụp thêm ảnh";
}

async function liveFrame() {
  if (!live) return;
  try {
    const response = await fetch("/api/capture/preview?t=" + Date.now());
    if (response.ok && live) {
      const image = $("preview");
      const old = image.src;
      image.src = URL.createObjectURL(await response.blob());
      if (old.startsWith("blob:")) URL.revokeObjectURL(old);
      $("preview-box").classList.add("live");
    }
  } catch {
    // the next round tries again
  }
  if (live) liveTimer = setTimeout(liveFrame, LIVE_GAP_MS);
}

async function startLive() {
  const id = $("source-select").value;
  if (!id) return;
  regionsMessage("");
  liveOwnsCapture = false;
  if (!capturing) {
    const response = await api("/api/capture", { body: { source_id: id } });
    if (!response.ok) return regionsMessage(await errorText(response, "Không chụp được (mã lỗi " + response.status + ")."));
    liveOwnsCapture = true;
    showCaptureStatus(await response.json(), true);
  }
  pictureSource = id;
  live = true;
  showLiveButton();
  liveFrame();
}

async function stopLive() {
  if (!live) return;
  live = false;
  clearTimeout(liveTimer);
  showLiveButton();
  if (!liveOwnsCapture) return;
  liveOwnsCapture = false;
  const watching = (await (await api("/api/watch")).json()).watching;
  if (!watching) showCaptureStatus(await (await api("/api/capture", { method: "DELETE" })).json(), true);  // the last frame stays as the picture
}

// Take the picture by itself when the region editor is on screen and shows another source (or none).
function ensurePicture() {
  const visible = !$("view-profile").hidden && !$("sub-regions").hidden;
  if (!visible) stopLive();
  if (visible && $("source-select").value && pictureSource !== $("source-select").value && !capturing) takeSnapshot();
}

// While reading, notice a capture that ended by itself (the window was closed): no pictures are fetched.
async function refreshCaptureStatus() {
  if (!capturing) return;
  const status = await (await api("/api/capture")).json();
  if (!status.running) showCaptureStatus(status);
}

/* ---------- regions ---------- */

async function loadRegions() {
  const response = await api("/api/regions");
  if (response.ok) regions = await response.json();
  renderRegions();
}

async function saveRegions() {
  const response = await api("/api/regions", { method: "PUT", body: regions });
  if (!response.ok) {
    regionsMessage(await errorText(response, "Không lưu được các vùng."));
    await loadRegions();
    return false;
  }
  regions = await response.json();
  regionsMessage("");
  renderRegions();
  return true;
}

function nextName() {
  let n = regions.length + 1;
  const used = new Set(regions.map((r) => r.name.toLowerCase()));
  while (used.has(("Vùng " + n).toLowerCase())) n += 1;
  return "Vùng " + n;
}

function addRegion(x, y, w, h) {
  const engine = engineAvailable.rapidocr ? "rapidocr" : "windows";
  regions.push({ name: nextName(), x, y, w, h, action: "speak", engine });
  selectedIndex = regions.length - 1;
  saveRegions();
}

function renderRegions() {
  const list = $("regions");
  list.replaceChildren();
  list.hidden = regions.length === 0;
  regions.forEach((region, index) => {
    const card = document.createElement("div");
    card.className = "region-card" + (index === selectedIndex ? " selected" : "");
    card.addEventListener("click", () => { selectedIndex = index; drawOverlay(); });

    const name = document.createElement("input");
    name.type = "text";
    name.value = region.name;
    name.maxLength = 40;
    name.setAttribute("aria-label", "Tên vùng");
    name.addEventListener("change", () => { region.name = name.value; saveRegions(); });
    const remove = document.createElement("button");
    remove.textContent = "Xóa";
    remove.addEventListener("click", () => {
      regions.splice(index, 1);
      selectedIndex = -1;
      saveRegions();
    });
    const mode = selectOf(region, "mode", [["auto", "Tự động"], ["manual", "Bấm phím"]]);
    mode.setAttribute("aria-label", "Chế độ");
    mode.classList.add("mode");
    mode.title = "Tự động: quét liên tục. Bấm phím: chỉ đọc khi bấm phím tắt (xem trang Thiết lập).";
    const top = document.createElement("div");
    top.className = "region-line";
    top.append(name, mode, remove);

    const action = selectOf(region, "action", [["speak", "Phụ đề + đọc"], ["subtitle", "Chỉ phụ đề"]]);
    const engine = selectOf(region, "engine", [["rapidocr", "RapidOCR"], ["windows", "Windows OCR"]], true);
    action.setAttribute("aria-label", "Hành động");
    engine.setAttribute("aria-label", "OCR");
    const test = document.createElement("button");
    test.textContent = "Thử OCR";
    const bottom = document.createElement("div");
    bottom.className = "region-line";
    bottom.append(action, engine, test);

    const result = document.createElement("span");
    result.className = "ocr-result";
    if (ocrResults[region.name]) {
      result.textContent = ocrResults[region.name].text;
      result.classList.toggle("bad", !!ocrResults[region.name].bad);
    }
    test.addEventListener("click", () => testOcr(region, test, result));
    card.append(top, bottom, result);
    list.append(card);
  });
  drawOverlay();
}
function selectOf(region, field, options, markUnavailable = false) {
  const select = document.createElement("select");
  for (const [value, label] of options) {
    const missing = markUnavailable && engineAvailable[value] === false;
    if (missing && region[field] !== value) continue;  // offer only engines that are installed
    select.add(new Option(missing ? label + " (chưa cài)" : label, value));
  }
  select.value = region[field];
  select.addEventListener("change", () => { region[field] = select.value; saveRegions(); });
  return select;
}

async function testOcr(region, button, result) {
  button.disabled = true;
  result.className = "ocr-result";
  result.textContent = "Đang đọc…";
  try {
    const response = await api("/api/ocr-test", { body: { region } });
    if (!response.ok) {
      const text = await errorText(response, "Không đọc được.");
      ocrResults[region.name] = { text, bad: true };
    } else {
      const data = await response.json();
      ocrResults[region.name] = { text: (data.text || "(không thấy chữ)") + "  · " + data.ms + " ms", bad: !data.text };
    }
  } finally {
    button.disabled = false;
    result.textContent = ocrResults[region.name].text;
    result.classList.toggle("bad", !!ocrResults[region.name].bad);
  }
}

/* ---------- overlay: draw and drag regions ---------- */

function drawOverlay() {
  const canvas = $("overlay");
  const ratio = window.devicePixelRatio || 1;
  const width = canvas.clientWidth, height = canvas.clientHeight;
  if (!width || !height) return;
  canvas.width = Math.round(width * ratio);
  canvas.height = Math.round(height * ratio);
  const ctx = canvas.getContext("2d");
  ctx.scale(ratio, ratio);
  ctx.clearRect(0, 0, width, height);
  ctx.font = "13px system-ui, sans-serif";
  regions.forEach((r, i) => {
    const color = REGION_COLORS[i % REGION_COLORS.length];
    ctx.lineWidth = i === selectedIndex ? 3 : 2;
    ctx.strokeStyle = color;
    ctx.fillStyle = color + "22";
    ctx.fillRect(r.x * width, r.y * height, r.w * width, r.h * height);
    ctx.strokeRect(r.x * width, r.y * height, r.w * width, r.h * height);
    ctx.fillStyle = color;
    ctx.fillText(r.name, r.x * width + 4, Math.max(14, r.y * height - 5));
    if (i === selectedIndex) {
      for (const [hx, hy] of [[0, 0], [.5, 0], [1, 0], [0, .5], [1, .5], [0, 1], [.5, 1], [1, 1]]) {
        ctx.fillRect((r.x + r.w * hx) * width - 4, (r.y + r.h * hy) * height - 4, 8, 8);
      }
    }
  });
  if (drag) {
    const box = dragBox();
    ctx.setLineDash([6, 4]);
    ctx.strokeStyle = "#ffffff";
    ctx.lineWidth = 1.5;
    ctx.strokeRect(box.x * width, box.y * height, box.w * width, box.h * height);
    ctx.setLineDash([]);
  }
}

function pointer(event) {
  const rect = $("overlay").getBoundingClientRect();
  const clamp = (v) => Math.min(1, Math.max(0, v));
  return { x: clamp((event.clientX - rect.left) / rect.width), y: clamp((event.clientY - rect.top) / rect.height) };
}

function dragBox() {
  const x = Math.min(drag.start.x, drag.now.x), y = Math.min(drag.start.y, drag.now.y);
  return { x, y, w: Math.abs(drag.now.x - drag.start.x), h: Math.abs(drag.now.y - drag.start.y) };
}

/* A region is changed in place: drag its body to move it, an edge or a corner to resize it. */
const EDGE_PX = 8;
const CURSORS = { move: "move", n: "ns-resize", s: "ns-resize", e: "ew-resize", w: "ew-resize", ne: "nesw-resize", sw: "nesw-resize", nw: "nwse-resize", se: "nwse-resize" };

function hitTest(point) {
  const canvas = $("overlay");
  const width = canvas.clientWidth, height = canvas.clientHeight;
  const px = point.x * width, py = point.y * height;
  if (selectedIndex >= 0 && regions[selectedIndex]) {
    const r = regions[selectedIndex];
    const x0 = r.x * width, x1 = (r.x + r.w) * width, y0 = r.y * height, y1 = (r.y + r.h) * height;
    if (px >= x0 - EDGE_PX && px <= x1 + EDGE_PX && py >= y0 - EDGE_PX && py <= y1 + EDGE_PX) {
      const vertical = Math.abs(py - y0) <= EDGE_PX ? "n" : Math.abs(py - y1) <= EDGE_PX ? "s" : "";
      const horizontal = Math.abs(px - x0) <= EDGE_PX ? "w" : Math.abs(px - x1) <= EDGE_PX ? "e" : "";
      if (vertical || horizontal) return { index: selectedIndex, mode: vertical + horizontal };
    }
  }
  for (let i = regions.length - 1; i >= 0; i--) {
    const r = regions[i];
    if (point.x >= r.x && point.x <= r.x + r.w && point.y >= r.y && point.y <= r.y + r.h) return { index: i, mode: "move" };
  }
  return null;
}

function editedBox(edit, now) {
  const dx = now.x - edit.start.x, dy = now.y - edit.start.y, o = edit.orig;
  const clamp = (v, low, high) => Math.min(high, Math.max(low, v));
  if (edit.mode === "move") return { x: clamp(o.x + dx, 0, 1 - o.w), y: clamp(o.y + dy, 0, 1 - o.h), w: o.w, h: o.h };
  let left = o.x, right = o.x + o.w, top = o.y, bottom = o.y + o.h;
  if (edit.mode.includes("w")) left = clamp(left + dx, 0, right - MIN_DRAG_RATIO);
  if (edit.mode.includes("e")) right = clamp(right + dx, left + MIN_DRAG_RATIO, 1);
  if (edit.mode.includes("n")) top = clamp(top + dy, 0, bottom - MIN_DRAG_RATIO);
  if (edit.mode.includes("s")) bottom = clamp(bottom + dy, top + MIN_DRAG_RATIO, 1);
  return { x: left, y: top, w: right - left, h: bottom - top };
}

let edit = null;

function setupOverlay() {
  const canvas = $("overlay");
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    const point = pointer(e);
    const hit = hitTest(point);
    if (hit) {
      selectedIndex = hit.index;
      const r = regions[hit.index];
      edit = { index: hit.index, mode: hit.mode, start: point, orig: { x: r.x, y: r.y, w: r.w, h: r.h }, moved: false };
      renderRegions();
    } else {
      drag = { start: point, now: point };
    }
  });
  canvas.addEventListener("pointermove", (e) => {
    const point = pointer(e);
    if (edit) {
      Object.assign(regions[edit.index], editedBox(edit, point));
      edit.moved = true;
      drawOverlay();
    } else if (drag) {
      drag.now = point;
      drawOverlay();
    } else {
      const hit = hitTest(point);
      canvas.style.cursor = hit ? CURSORS[hit.mode] : "crosshair";
    }
  });
  canvas.addEventListener("pointerup", () => {
    stopLive();  // the drag is over: the picture holds still
    if (edit) {
      const finished = edit;
      edit = null;
      if (finished.moved) saveRegions();
      return;
    }
    if (!drag) return;
    const box = dragBox();
    drag = null;
    if (box.w >= MIN_DRAG_RATIO && box.h >= MIN_DRAG_RATIO) addRegion(box.x, box.y, box.w, box.h);
    else drawOverlay();
  });
  canvas.addEventListener("pointercancel", () => {
    if (edit) {
      Object.assign(regions[edit.index], edit.orig);
      edit = null;
    }
    drag = null;
    drawOverlay();
  });
  document.addEventListener("keydown", (e) => {
    const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
    if (e.key === "Delete" && !typing && selectedIndex >= 0 && !$("view-profile").hidden) {
      regions.splice(selectedIndex, 1);
      selectedIndex = -1;
      saveRegions();
    }
  });
  new ResizeObserver(drawOverlay).observe($("preview-box"));
  $("preview").addEventListener("load", drawOverlay);
}

async function initCapture() {
  setupOverlay();
  $("source-refresh").addEventListener("click", loadSources);
  $("capture-snapshot").addEventListener("click", () => (live ? stopLive() : startLive()));
  $("source-select").addEventListener("change", takeSnapshot);
  await loadSources();
  await loadRegions();
  const status = await (await api("/api/capture")).json();
  showCaptureStatus(status);
  if (status.frame) showPicture();
}

initCapture();
