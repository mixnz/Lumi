"use strict";
// Translation on this PC: start and stop the local model server.
// Uses `$` from app.js, `api` and `errorText` from capture.js, `loadEngines` from engines.js.

const LOCAL_TEXT = { stopped: "Đang tắt", starting: "Đang nạp mô hình…", running: "Đang chạy", failed: "Lỗi" };
let localStatus = null;

function localMessage(text) {
  $("local-message").textContent = text || "";
}

function showLocal(status) {
  localStatus = status;
  const select = $("local-model");
  const chosen = select.value || status.model;
  select.replaceChildren(...status.models.map((m) => new Option(m.title, m.id)));
  if (status.models.some((m) => m.id === chosen)) select.value = chosen;
  const kind = status.state === "running" ? "ok" : status.state === "failed" ? "bad" : "";
  setBadge($("local-state"), LOCAL_TEXT[status.state] || status.state, kind);
  const busy = status.state === "starting";
  $("local-toggle").textContent = status.state === "running" || busy ? "Tắt" : "Bật";
  $("local-toggle").disabled = status.models.length === 0;
  select.disabled = status.state !== "stopped" && status.state !== "failed";
  localMessage(status.models.length === 0 ? "Chưa có mô hình dịch nào được cài." : status.error);
}

async function refreshLocal() {
  const response = await api("/api/local-llm");
  if (!response.ok) return;
  const before = localStatus && localStatus.state;
  const status = await response.json();
  showLocal(status);
  if (before === "starting" && status.state === "running") loadEngines();
}

async function toggleLocal() {
  localMessage("");
  if (localStatus.state === "running" || localStatus.state === "starting") {
    showLocal(await (await api("/api/local-llm", { method: "DELETE" })).json());
    return;
  }
  const response = await api("/api/local-llm", { body: { model: $("local-model").value } });
  if (!response.ok) return localMessage(await errorText(response, "Không bật được."));
  showLocal(await response.json());
  loadEngines();
}

$("local-toggle").addEventListener("click", toggleLocal);
refreshLocal();
setInterval(refreshLocal, 2000);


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
