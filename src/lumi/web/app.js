"use strict";

const $ = (id) => document.getElementById(id);
const HISTORY_LIMIT = 50;

const messageTimers = new WeakMap();

// Show a status line. A success ("ok") flashes and clears itself after a few seconds, so the next
// save is visibly a new one; an error stays until something else replaces it.
function showMessage(el, text, kind) {
  clearTimeout(messageTimers.get(el));
  el.textContent = text || "";
  el.className = "message";
  if (kind) {
    void el.offsetWidth; // restart the CSS flash
    el.className = "message " + kind;
  }
  if (text && kind === "ok") messageTimers.set(el, setTimeout(() => { el.textContent = ""; el.className = "message"; }, 3500));
}

function setBadge(el, text, kind) {
  el.textContent = text;
  el.className = "badge" + (kind ? " " + kind : "");
}

function showSubtitle(event) {
  const vi = $("vi");
  if (event.error) {
    vi.textContent = "Không dịch được: " + event.error;
    vi.className = "vi error";
  } else {
    vi.textContent = event.vietnamese;
    vi.className = "vi";
  }
  $("en").textContent = event.error || event.english !== event.vietnamese ? event.english : ""; // read-only language: one line
}

function addHistory(html) {
  const li = document.createElement("li");
  li.append(...html);
  const list = $("history");
  list.prepend(li);
  while (list.children.length > HISTORY_LIMIT) list.lastChild.remove();
}

function span(text, className) {
  const s = document.createElement("div");
  s.textContent = text;
  if (className) s.className = className;
  return s;
}

const VOICE_LABELS = { "cpu-light": "CPU nhẹ (khuyên dùng)", cpu: "CPU chất lượng cao", gpu: "GPU (NVIDIA)", remote: "Máy chủ giọng nói (máy khác)" };
const ENGINE_TEXT = { none: "Chưa nạp giọng", loading: "Đang nạp giọng…", ready: "Giọng sẵn sàng", failed: "Nạp giọng lỗi" };

function showEngine(status) {
  const kind = status.state === "ready" ? "ok" : status.state === "failed" ? "bad" : "";
  let text = ENGINE_TEXT[status.state] || status.state;
  if (status.profile && status.state !== "none") text += " (" + (VOICE_LABELS[status.profile] || status.profile) + ")";
  setBadge($("engine-state"), text, kind);
  setBadge($("voice-state"), text, kind);
  $("engine-load").disabled = status.state === "loading";
  const select = $("engine-select");
  if (status.profile && [...select.options].some((o) => o.value === status.profile)) select.value = status.profile;
  $("voice-message").textContent = status.error ? "Lỗi giọng đọc: " + status.error : "";
}

function showSpeech(status) {
  if (status.state === "speaking") {
    setBadge($("speech-state"), "Đang đọc · chờ " + status.waiting + " · ×" + status.speed.toFixed(1), "ok");
  } else {
    setBadge($("speech-state"), "Rảnh", "");
  }
}

function handle(event) {
  switch (event.type) {
    case "subtitle":
      showSubtitle(event);
      addHistory([span(event.english), span(event.error ? "— " + event.error : event.english === event.vietnamese ? "" : event.vietnamese, event.error ? "skipped" : "vi-line")]);
      break;
    case "engine": showEngine(event); break;
    case "speech": showSpeech(event); break;
    case "skipped":
      addHistory([span("Không đọc được: " + event.text, "skipped"), span(event.error, "skipped")]);
      break;
  }
}

let socket;
function connect() {
  socket = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
  socket.onopen = () => setBadge($("connection"), "Đã kết nối", "ok");
  socket.onmessage = (m) => handle(JSON.parse(m.data));
  socket.onclose = () => {
    setBadge($("connection"), "Mất kết nối", "bad");
    setTimeout(connect, 1500);
  };
}

async function send() {
  const text = $("text").value.trim();
  if (!text) return;
  $("message").textContent = "";
  const response = await fetch("/api/text", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ text }),
  });
  if (response.ok) $("text").value = "";
  else $("message").textContent = (await response.json()).detail || "Gửi lỗi.";
}

async function loadEngine() {
  $("voice-message").textContent = "";
  const response = await fetch("/api/engine", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ profile: $("engine-select").value }),
  });
  if (!response.ok) $("voice-message").textContent = (await response.json()).detail || "Nạp giọng lỗi.";
}

async function init() {
  const status = await (await fetch("/api/status")).json();
  const select = $("engine-select");
  for (const profile of [...status.profiles, "remote"]) select.add(new Option(VOICE_LABELS[profile] || profile, profile));
  if (status.profiles.includes("cpu-light")) select.value = "cpu-light";  // runs on every PC
  showEngine(status.engine);
  showSpeech({ state: "idle" });
  connect();
}

$("send").addEventListener("click", send);
$("engine-load").addEventListener("click", loadEngine);
$("text").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send();
});
init();
