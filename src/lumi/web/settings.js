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
