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
  message.textContent = response.ok ? "Đã lưu." : await errorText(response, "Không lưu được.");
  message.className = "message" + (response.ok ? " ok" : "");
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
  $("cache-enabled").checked = data.enabled;
  $("cache-count").textContent = data.entries + " câu đang được nhớ";
}

$("cache-enabled").addEventListener("change", async () => {
  const response = await api("/api/cache", { method: "PUT", body: { enabled: $("cache-enabled").checked } });
  const message = $("cache-message");
  message.textContent = response.ok ? "Đã lưu." : await errorText(response, "Không lưu được.");
  message.className = "message" + (response.ok ? " ok" : "");
});
$("cache-clear").addEventListener("click", async () => {
  await api("/api/cache", { method: "DELETE" });
  await loadCache();
  $("cache-message").textContent = "Đã xóa.";
});
$("nav-settings").addEventListener("click", loadCache);
loadCache();
