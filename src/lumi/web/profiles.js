"use strict";
// Profiles (separate settings per setup) and the screen-reading switch.
// Uses `$` from app.js and `api`, `errorText`, `loadRegions` from capture.js.

let engineInfo = { translators: [], default_provider: "", ocr: {} };

function parseGlossary(text) {
  const glossary = {};
  for (const [index, line] of text.split("\n").entries()) {
    if (!line.trim()) continue;
    const at = line.indexOf("=");
    if (at < 1 || !line.slice(at + 1).trim()) throw new Error("Dòng " + (index + 1) + " cần dạng: English = Tiếng Việt");
    glossary[line.slice(0, at).trim()] = line.slice(at + 1).trim();
  }
  return glossary;
}

function glossaryText(glossary) {
  return Object.entries(glossary).map(([term, target]) => term + " = " + target).join("\n");
}

function fillProviderSelect(current) {
  const select = $("p-provider");
  select.replaceChildren(new Option("(mặc định của app)", ""));
  for (const t of engineInfo.translators) {
    if (t.configured || t.name === current) select.add(new Option(t.name + (t.configured ? "" : " (chưa cấu hình)"), t.name));
  }
  if (current && ![...select.options].some((o) => o.value === current)) select.add(new Option(current, current));
  select.value = current;
}

function profileMessage(text, kind) {
  const el = $("p-message");
  el.textContent = text || "";
  el.className = "message" + (kind ? " " + kind : "");
}

let activeProfile = null;
let profileList = [];
let activeProfileId = "";

function renderProfileList() {
  const watching = $("run-toggle").classList.contains("running");
  $("profile-list").replaceChildren(...profileList.map((p) => {
    const item = document.createElement("li");
    const button = document.createElement("button");
    button.textContent = p.name;
    button.title = p.name;
    const current = p.id === activeProfileId && !settingsOpen();
    if (current) button.setAttribute("aria-current", "true");
    if (p.id === activeProfileId && watching) button.className = "running";
    button.addEventListener("click", () => { showProfileView(); if (p.id !== activeProfileId) switchProfile(p.id); });
    item.append(button);
    return item;
  }));
}

function showProfile(profile) {
  activeProfile = profile;
  $("p-name").value = profile.name;
  $("p-never").value = profile.never_translate.join("\n");
  $("p-glossary").value = glossaryText(profile.glossary);
  fillProviderSelect(profile.translator_provider);
  $("p-model").value = profile.translator_model;
  $("p-context").value = profile.context_lines;
  $("p-poll").value = profile.poll_ms;
  $("p-stable").value = profile.stable_ms;
  $("profile-title").textContent = profile.name;
  profileMessage("");
}

async function loadProfiles() {
  const data = await (await api("/api/profiles")).json();
  profileList = data.profiles;
  activeProfileId = data.active;
  renderProfileList();
  const profile = await (await api("/api/profile")).json();
  showProfile(profile);
  await loadRegions();
  await loadSources();
  if (!capturing) selectSavedSource(profile.source);
  await showWatch();
  const status = await (await api("/api/status")).json();
  if (status.profile.startup_error) {
    profileMessage("Profile này chưa dùng được nhà cung cấp đã chọn: " + status.profile.startup_error);
  }
}

// The source belongs to the profile (one profile per game or app). Fetch the profile again first:
// the regions are saved by their own route, so the copy in `activeProfile` may be stale.
async function saveProfileSource(source) {
  const fresh = await (await api("/api/profile")).json();
  if (fresh.source === source) return;
  const body = { ...fresh, source };
  delete body.id;
  const response = await api("/api/profiles/" + fresh.id, { method: "PUT", body });
  if (response.ok) activeProfile = await response.json();
}

async function switchProfile(id) {
  await stopRun();  // another game or app: its own source is chosen below
  const response = await api("/api/profiles/" + id + "/activate", { method: "POST", body: {} });
  if (!response.ok) profileMessage(await errorText(response, "Không chuyển được profile."));
  await loadProfiles();
}

async function createProfile(copy) {
  const suggestion = copy ? activeProfile.name + " (bản sao)" : "Profile mới";
  const name = prompt("Tên profile:", suggestion);
  if (!name) return;
  const body = { name };
  if (copy) body.copy_from = activeProfile.id;
  const response = await api("/api/profiles", { method: "POST", body });
  if (!response.ok) return profileMessage(await errorText(response, "Không tạo được profile."));
  await switchProfile((await response.json()).id);
}

async function deleteProfile() {
  if (!confirm("Xóa profile “" + activeProfile.name + "”?")) return;
  const response = await api("/api/profiles/" + activeProfile.id, { method: "DELETE" });
  if (!response.ok) profileMessage(await errorText(response, "Không xóa được profile."));
  await loadProfiles();
}

async function saveProfile() {
  let glossary;
  try {
    glossary = parseGlossary($("p-glossary").value);
  } catch (error) {
    return profileMessage(error.message);
  }
  const body = {
    ...activeProfile,
    name: $("p-name").value,
    never_translate: $("p-never").value.split("\n").map((t) => t.trim()).filter(Boolean),
    glossary,
    translator_provider: $("p-provider").value.trim(),
    translator_model: $("p-model").value.trim(),
    context_lines: Number($("p-context").value),
    poll_ms: Number($("p-poll").value),
    stable_ms: Number($("p-stable").value),
  };
  delete body.id;
  const response = await api("/api/profiles/" + activeProfile.id, { method: "PUT", body });
  if (!response.ok) return profileMessage(await errorText(response, "Không lưu được profile."));
  await loadProfiles();
  profileMessage("Đã lưu.", "ok");
}

async function showWatch() {
  const status = await (await api("/api/watch")).json();
  const badge = $("watch-status");
  badge.textContent = status.error ? "Lỗi OCR: " + status.error : status.watching ? "Đang đọc màn hình" : "Không đọc";
  badge.className = "badge" + (status.error ? " bad" : status.watching ? " ok" : "");
  const button = $("run-toggle");
  button.textContent = status.watching ? "■ Dừng" : "▶ Bắt đầu";
  button.classList.toggle("running", status.watching);
  renderProfileList();
  return status;
}

async function stopRun() {
  const status = await (await api("/api/watch")).json();
  if (status.watching) await api("/api/watch", { method: "DELETE" });
  if (capturing) await stopCapture();
  await showWatch();
}

// One button: capture the profile's source, then read it. Stopping ends both.
async function runToggle() {
  const status = await (await api("/api/watch")).json();
  if (status.watching) return stopRun();
  showProfileView();
  if (!capturing) {
    await startCapture();
    for (let i = 0; i < 20 && capturing; i++) {  // wait for the first frame (up to 4 s)
      const state = await (await api("/api/capture")).json();
      if (state.frame) break;
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
  }
  if (!capturing) return;
  if (regions.length === 0) return regionsMessage("Kéo chuột trên ảnh để vẽ ít nhất một vùng chứa chữ, rồi bấm Bắt đầu.");
  const response = await api("/api/watch", { method: "POST" });
  if (!response.ok) regionsMessage(await errorText(response, "Không bắt đầu đọc được."));
  await showWatch();
}

async function initProfiles() {
  $("profile-add").addEventListener("click", () => createProfile(false));
  $("profile-copy").addEventListener("click", () => createProfile(true));
  $("profile-delete").addEventListener("click", deleteProfile);
  $("p-save").addEventListener("click", saveProfile);
  $("p-save-advanced").addEventListener("click", saveProfile);
  $("run-toggle").addEventListener("click", runToggle);
  await loadEngines();
  await loadProfiles();
  setInterval(showWatch, 3000);
}


