"use strict";
// Layout: the sidebar picks a profile (a game or app) or the general settings; the profile view has
// three sub-sections; the dock at the bottom always shows the current subtitle.
// The sidebar, the top bar and the checklist are React parts: they ask for a view with window events
// (`lumi:open-settings`, `lumi:open-profile`) and read the current one from `window.lumiPage`.
// Uses `$` from app.js, `api` from capture.js and the profile helpers from profiles.js.

const SUBS = ["regions", "glossary", "advanced"];  // "glossary" and "advanced" are drawn by the React part

function settingsOpen() {
  return !$("view-settings").hidden;
}

function announceView() {
  window.lumiPage = { ...window.lumiPage, view: settingsOpen() ? "settings" : "profile" };
  window.dispatchEvent(new CustomEvent("lumi:view-changed"));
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
  announceView();
  drawOverlay();
  ensurePicture();
}

function showSettingsView() {
  stopLive();
  $("view-profile").hidden = true;
  $("view-settings").hidden = false;
  announceView();
}

for (const button of document.querySelectorAll("#subnav button")) {
  button.addEventListener("click", () => showSub(button.dataset.sub));
}
window.addEventListener("lumi:open-settings", showSettingsView);
$("drawer-toggle").addEventListener("click", () => {
  const drawer = $("drawer");
  drawer.hidden = !drawer.hidden;
  $("drawer-toggle").textContent = drawer.hidden ? "Lịch sử ▴" : "Lịch sử ▾";
});

showSub("regions");
showProfileView();
initProfiles();
