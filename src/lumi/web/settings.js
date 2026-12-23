"use strict";
// Small settings cards: lower the other programs while Lumi speaks, and the translation cache.
// Uses `$` from app.js, `api` and `errorText` from capture.js.

/* ---------- lower the other programs while Lumi speaks ---------- */

async function loadDucking() {
  const response = await api("/api/ducking");
  if (!response.ok) return;
  const data = await response.json();
  $("duck-enabled").checked = data.enabled;
  $("duck-level").value = data.level;
  $("duck-value").textContent = data.level;
  $("duck-level").disabled = !data.enabled;
}

async function saveDucking() {
  const message = $("duck-message");
  const response = await api("/api/ducking", {
    method: "PUT",
    body: { enabled: $("duck-enabled").checked, level: Number($("duck-level").value) },
  });
  showMessage(message, response.ok ? "Đã lưu." : await errorText(response, "Không lưu được."), response.ok ? "ok" : "");
  $("duck-level").disabled = !$("duck-enabled").checked;
}

$("duck-enabled").addEventListener("change", saveDucking);
$("duck-level").addEventListener("input", () => { $("duck-value").textContent = $("duck-level").value; });
$("duck-level").addEventListener("change", saveDucking);
loadDucking();

/* ---------- translation cache ---------- */

async function loadCache() {
  const response = await api("/api/cache");
  if (!response.ok) return;
  const data = await response.json();
  $("cache-count").textContent = data.entries + " câu đang được nhớ";
}

$("cache-clear").addEventListener("click", async () => {
  await api("/api/cache", { method: "DELETE" });
  await loadCache();
  showMessage($("cache-message"), "Đã xóa.", "ok");
});
$("nav-settings").addEventListener("click", loadCache);
loadCache();

/* ---------- subtitle drawn over the game ---------- */

async function loadOverlay() {
  const response = await api("/api/overlay");
  if (!response.ok) return;
  const data = await response.json();
  $("overlay-enabled").checked = data.enabled;
  $("overlay-lines").value = data.lines;
  $("overlay-font").value = data.font_size;
  $("overlay-background").value = data.background;
  $("overlay-offset").value = data.offset;
}

async function saveOverlay() {
  const message = $("overlay-message");
  const body = { enabled: $("overlay-enabled").checked };
  try {
    for (const [key, id, label] of [["lines", "overlay-lines", "Số câu"], ["font_size", "overlay-font", "Cỡ chữ"], ["background", "overlay-background", "Độ đậm nền"], ["offset", "overlay-offset", "Độ nâng"]]) {
      body[key] = wholeNumber(id, label);
    }
  } catch (error) {
    showMessage(message, error.message, "");
    return;
  }
  const response = await api("/api/overlay", { method: "PUT", body });
  showMessage(message, response.ok ? "Đã lưu." : await errorText(response, "Không lưu được."), response.ok ? "ok" : "");
}

$("overlay-save").addEventListener("click", saveOverlay);
$("overlay-enabled").addEventListener("change", saveOverlay);
$("nav-settings").addEventListener("click", loadOverlay);
loadOverlay();

/* ---------- hotkeys of the manual regions ---------- */

const KEY_NAMES = {
  BracketLeft: "[", BracketRight: "]", Semicolon: ";", Equal: "=", Comma: ",", Minus: "-", Period: ".",
  Slash: "/", Backquote: "`", Backslash: "\\", Quote: "'", Space: "Space", Tab: "Tab", Enter: "Enter",
  Insert: "Insert", Delete: "Delete", Home: "Home", End: "End", PageUp: "PageUp", PageDown: "PageDown",
  ArrowLeft: "Left", ArrowUp: "Up", ArrowRight: "Right", ArrowDown: "Down",
};

// "Ctrl+Alt+[" from a key press, or "" when only a modifier is held.
function comboFromEvent(event) {
  const code = event.code;
  let key = KEY_NAMES[code];
  if (!key && /^Key[A-Z]$/.test(code)) key = code.slice(3);
  if (!key && /^Digit[0-9]$/.test(code)) key = code.slice(5);
  if (!key && /^F([1-9]|1[0-9]|2[0-4])$/.test(code)) key = code;
  if (!key) return "";
  const parts = [];
  if (event.ctrlKey) parts.push("Ctrl");
  if (event.altKey) parts.push("Alt");
  if (event.shiftKey) parts.push("Shift");
  if (event.metaKey) parts.push("Win");
  return [...parts, key].join("+");
}

async function loadHotkeys() {
  const response = await api("/api/hotkeys");
  if (!response.ok) return;
  showHotkeys(await response.json());
}

function showHotkeys(data) {
  $("hotkey-cycle").value = data.cycle || "(tắt)";
  $("hotkey-scan").value = data.scan || "(tắt)";
  $("hotkey-seconds").value = data.seconds;
  const problems = Object.entries(data.errors || {}).filter(([, text]) => text);
  if (problems.length) {
    const names = { cycle: "Phím chuyển vùng", scan: "Phím đọc vùng" };
    showMessage($("hotkey-message"), problems.map(([key, text]) => names[key] + ": " + text).join(" "), "");
  }
}

async function saveHotkeys(changes) {
  const message = $("hotkey-message");
  const current = await (await api("/api/hotkeys")).json();
  let seconds;
  try {
    seconds = wholeNumber("hotkey-seconds", "Thời gian đọc");
  } catch (error) {
    return showMessage(message, error.message, "");
  }
  const body = { cycle: current.cycle, scan: current.scan, seconds, ...changes };
  const response = await api("/api/hotkeys", { method: "PUT", body });
  if (!response.ok) return showMessage(message, await errorText(response, "Không lưu được."), "");
  const data = await response.json();
  showHotkeys(data);
  if (!Object.values(data.errors).some(Boolean)) showMessage(message, "Đã lưu.", "ok");
}

for (const [id, field] of [["hotkey-cycle", "cycle"], ["hotkey-scan", "scan"]]) {
  const input = $(id);
  input.addEventListener("focus", () => { input.classList.add("recording"); input.dataset.before = input.value; input.value = "Bấm tổ hợp phím…"; });
  input.addEventListener("blur", () => { input.classList.remove("recording"); if (input.value === "Bấm tổ hợp phím…") input.value = input.dataset.before; });
  input.addEventListener("keydown", (event) => {
    event.preventDefault();
    if (event.key === "Escape") return input.blur();
    if (event.key === "Backspace" && !event.ctrlKey && !event.altKey) {
      input.blur();
      return saveHotkeys({ [field]: "" });
    }
    const combo = comboFromEvent(event);
    if (!combo) return;  // only a modifier so far
    input.blur();
    saveHotkeys({ [field]: combo });
  });
}
$("hotkey-seconds").addEventListener("change", () => saveHotkeys({}));
$("nav-settings").addEventListener("click", loadHotkeys);
loadHotkeys();

