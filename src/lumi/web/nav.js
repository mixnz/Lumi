"use strict";
// Layout: the sidebar picks a profile (a game or app) or the general settings; the profile view has
// three sub-sections; the dock at the bottom always shows the current subtitle.
// Uses `$` from app.js, `api` from capture.js and the profile helpers from profiles.js.

const SUBS = ["regions", "glossary", "advanced"];  // "glossary" and "advanced" are drawn by the React part

function settingsOpen() {
  return !$("view-settings").hidden;
}

function showSub(name) {
  if (!SUBS.includes(name)) name = "regions";
  $("sub-regions").hidden = name !== "regions";
  window.dispatchEvent(new CustomEvent("lumi:sub-changed", { detail: name }));
  for (const button of document.querySelectorAll("#subnav button")) {
    button.setAttribute("aria-selected", String(button.dataset.sub === name));
  }
  if (name === "regions") {
    drawOverlay();
    ensurePicture();
  } else {
    stopLive();
  }
}

function showProfileView() {
  $("view-profile").hidden = false;
  $("view-settings").hidden = true;
  $("nav-settings").removeAttribute("aria-current");
  renderProfileList();
  drawOverlay();
  ensurePicture();
}

function showSettingsView() {
  stopLive();
  $("view-profile").hidden = true;
  $("view-settings").hidden = false;
  $("nav-settings").setAttribute("aria-current", "true");
  renderProfileList();
}

for (const button of document.querySelectorAll("#subnav button")) {
  button.addEventListener("click", () => showSub(button.dataset.sub));
}
$("nav-settings").addEventListener("click", showSettingsView);
$("engine-state").addEventListener("click", showSettingsView);
$("translator-state").addEventListener("click", showSettingsView);
$("drawer-toggle").addEventListener("click", () => {
  const drawer = $("drawer");
  drawer.hidden = !drawer.hidden;
  $("drawer-toggle").textContent = drawer.hidden ? "Lịch sử ▴" : "Lịch sử ▾";
});

function stepItem(done, text, action, actionText) {
  const item = document.createElement("li");
  item.className = done ? "done" : "todo";
  item.append(document.createTextNode((done ? "✓ " : "") + text));
  if (!done && action) {
    const go = document.createElement("button");
    go.textContent = actionText;
    go.addEventListener("click", action);
    item.append(" ", go);
  }
  return item;
}

async function refreshStatus() {
  let status, components;
  try {
    status = await (await api("/api/status")).json();
    components = (await (await api("/api/components")).json()).components;
  } catch (error) {
    return;
  }
  const active = ((engineInfo && engineInfo.entries) || []).filter((e) => e.enabled).length;
  const hasTranslator = active > 0;
  const speechInstalled = !components.some((c) => c.id === "speech-cpu" && c.state !== "ready");
  setBadge($("translator-state"), hasTranslator ? "Dịch: " + (active > 1 ? active + " mô hình luân phiên" : "1 mô hình") : "Chưa có engine dịch", hasTranslator ? "ok" : "bad");
  const steps = [
    stepItem(status.engine.state === "ready", speechInstalled ? "Nạp giọng đọc." : "Tải thành phần giọng đọc, rồi nạp giọng.", showSettingsView, "Mở Thiết lập"),
    stepItem(hasTranslator, "Tick “Dịch” cho ít nhất một mô hình (khóa API hoặc mô hình trên máy này).", showSettingsView, "Mở Thiết lập"),
    stepItem(regions.length > 0, "Chọn nguồn, kéo chuột trên ảnh để vẽ vùng chứa chữ.", settingsOpen() ? () => { showProfileView(); showSub("regions"); } : null, "Mở profile"),
  ];
  $("start-steps").replaceChildren(...steps);
  $("banner").hidden = steps.every((s) => s.className === "done");
}

showSub("regions");
showProfileView();
initProfiles();
refreshStatus();
setInterval(refreshStatus, 2000);
