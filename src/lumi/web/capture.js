"use strict";
// Source picker, live preview and the multi-region editor. Uses `$` from app.js.

const REGION_COLORS = ["#7cc4ff", "#ffb74d", "#81c995", "#f48fb1", "#ce93d8", "#fff176", "#80cbc4", "#ff8a65", "#a5d6a7", "#90caf9"];
const MIN_DRAG_RATIO = 0.005;
const PREVIEW_INTERVAL_MS = 350;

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

async function loadSources() {
  const select = $("source-select");
  const previous = select.value;
  const response = await api("/api/sources");
  if (!response.ok) return regionsMessage(await errorText(response, "Không lấy được danh sách nguồn."));
  const data = await response.json();
  engineAvailable = data.engines;
  select.replaceChildren();
  for (const s of data.sources) {
    const label = (s.kind === "monitor" ? "Màn hình: " : "Cửa sổ: ") + s.title + " (" + s.width + "×" + s.height + ")";
    select.add(new Option(label, s.id));
  }
  if ([...select.options].some((o) => o.value === previous)) select.value = previous;
  renderRegions();
}

function showCaptureStatus(status) {
  capturing = status.running;
  const badge = $("capture-status");
  if (!status.running) setBadge(badge, "Chưa chụp", "");
  else if (!status.frame) setBadge(badge, "Đang chờ khung hình…", "");
  else setBadge(badge, "Đang chụp " + status.frame.width + "×" + status.frame.height, "ok");
  $("capture-start").disabled = status.running;
  $("capture-stop").disabled = !status.running;
  $("source-select").disabled = status.running;
  $("preview-box").classList.toggle("live", status.running && !!status.frame);
  if (status.running) schedulePreview();
  else $("preview").removeAttribute("src");
}

async function startCapture() {
  regionsMessage("");
  const response = await api("/api/capture", { body: { source_id: $("source-select").value } });
  if (!response.ok) return regionsMessage(await errorText(response, "Không bắt đầu chụp được."));
  showCaptureStatus(await response.json());
}

async function stopCapture() {
  showCaptureStatus(await (await api("/api/capture", { method: "DELETE" })).json());
}

let previewTimer = null;
function schedulePreview() {
  if (previewTimer !== null) return;
  previewTimer = setTimeout(loadPreview, PREVIEW_INTERVAL_MS);
}

async function loadPreview() {
  previewTimer = null;
  if (!capturing) return;
  const status = await (await api("/api/capture")).json();
  if (!status.running) return showCaptureStatus(status);
  if (status.frame) {
    $("preview").src = "/api/capture/preview?t=" + Date.now();
    $("preview-box").classList.add("live");
    const badge = $("capture-status");
    setBadge(badge, "Đang chụp " + status.frame.width + "×" + status.frame.height, "ok");
  }
  schedulePreview();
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
  const body = $("regions").querySelector("tbody");
  body.replaceChildren();
  regions.forEach((region, index) => {
    const row = document.createElement("tr");
    if (index === selectedIndex) row.className = "selected";
    row.addEventListener("click", () => { selectedIndex = index; drawOverlay(); });

    const name = document.createElement("input");
    name.type = "text";
    name.value = region.name;
    name.maxLength = 40;
    name.addEventListener("change", () => { region.name = name.value; saveRegions(); });
    row.append(cell(name));

    row.append(cell(selectOf(region, "action", [["speak", "Phụ đề + đọc"], ["subtitle", "Chỉ phụ đề"]])));
    row.append(cell(selectOf(region, "engine", [["rapidocr", "RapidOCR"], ["windows", "Windows OCR"]], true)));

    const test = document.createElement("button");
    test.textContent = "Thử OCR";
    const result = document.createElement("span");
    result.className = "ocr-result";
    if (ocrResults[region.name]) {
      result.textContent = ocrResults[region.name].text;
      result.classList.toggle("bad", !!ocrResults[region.name].bad);
    }
    test.addEventListener("click", () => testOcr(region, test, result));
    const testCell = cell(test);
    testCell.append(result);
    row.append(testCell);

    const remove = document.createElement("button");
    remove.textContent = "Xóa";
    remove.addEventListener("click", () => {
      regions.splice(index, 1);
      selectedIndex = -1;
      saveRegions();
    });
    row.append(cell(remove));
    body.append(row);
  });
  drawOverlay();
}

function cell(child) {
  const td = document.createElement("td");
  td.append(child);
  return td;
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

function setupOverlay() {
  const canvas = $("overlay");
  canvas.addEventListener("pointerdown", (e) => {
    canvas.setPointerCapture(e.pointerId);
    drag = { start: pointer(e), now: pointer(e) };
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!drag) return;
    drag.now = pointer(e);
    drawOverlay();
  });
  canvas.addEventListener("pointerup", () => {
    if (!drag) return;
    const box = dragBox();
    drag = null;
    if (box.w >= MIN_DRAG_RATIO && box.h >= MIN_DRAG_RATIO) addRegion(box.x, box.y, box.w, box.h);
    else drawOverlay();
  });
  canvas.addEventListener("pointercancel", () => { drag = null; drawOverlay(); });
  new ResizeObserver(drawOverlay).observe($("preview-box"));
  $("preview").addEventListener("load", drawOverlay);
}

async function initCapture() {
  setupOverlay();
  $("source-refresh").addEventListener("click", loadSources);
  $("capture-start").addEventListener("click", startCapture);
  $("capture-stop").addEventListener("click", stopCapture);
  await loadSources();
  await loadRegions();
  showCaptureStatus(await (await api("/api/capture")).json());
}

initCapture();
