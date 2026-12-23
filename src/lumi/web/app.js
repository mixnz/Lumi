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

function handle(event) {
  switch (event.type) {
    case "subtitle":
      showSubtitle(event);
      addHistory([span(event.english), span(event.error ? "— " + event.error : event.english === event.vietnamese ? "" : event.vietnamese, event.error ? "skipped" : "vi-line")]);
      break;
    case "skipped":
      addHistory([span("Không đọc được: " + event.text, "skipped"), span(event.error, "skipped")]);
      break;
  }
}

let socket;
function connect() {
  socket = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws");
  socket.onmessage = (m) => handle(JSON.parse(m.data));
  socket.onclose = () => {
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

async function init() {
  connect();
}

$("send").addEventListener("click", send);
$("text").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) send();
});
init();
