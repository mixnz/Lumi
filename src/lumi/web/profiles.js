"use strict";
// Profiles (separate settings per setup) and the screen-reading switch.
// Uses `$` from app.js and `api`, `errorText`, `loadRegions` from capture.js.

let engineInfo = { translators: [], entries: [], ocr: {} };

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

// The translators list is edited by the React part; this page only needs it for the provider select
// and the top-bar count, and reloads it when that part says it changed.
async function loadEngines() {
  const response = await api("/api/engines");
  if (!response.ok) return;
  engineInfo = await response.json();
  if (activeProfile) fillProviderSelect(activeProfile.translator_provider);
}

window.addEventListener("lumi:engines-changed", loadEngines);
window.addEventListener("lumi:components-changed", () => loadSources()); // the OCR engine list may have changed

function profileMessage(text, kind) {
  showMessage($("p-message"), text, kind);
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
  $("p-fast-poll").value = profile.fast_poll_ms;
  $("p-language").value = profile.source_language;
  $("profile-title").textContent = profile.name;
  profileMessage("");
}

async function loadProfiles() {
  const data = await (await api("/api/profiles")).json();
  profileList = data.profiles;
  const chosen = $("p-language").value;
  $("p-language").replaceChildren(...data.languages.map((l) => new Option(l.title, l.code)));
  if (data.languages.some((l) => l.code === chosen)) $("p-language").value = chosen;
  activeProfileId = data.active;
  renderProfileList();
  const profile = await (await api("/api/profile")).json();
  showProfile(profile);
  await loadRegions();
  await loadSources();
  if (!capturing) selectSavedSource(profile.source);
  ensurePicture();
  await showWatch();
  const status = await (await api("/api/status")).json();
  if (status.profile.startup_error) {
    profileMessage("Profile này chưa dùng được nhà cung cấp đã chọn: " + status.profile.startup_error);
  }
}

// The source belongs to the profile (one profile per game or app). Fetch the profile again first:
// the regions are saved by their own route, so the copy in `activeProfile` may be stale.
async function freshProfile() {
  return (await api("/api/profile")).json();
}

async function saveProfileSource(source) {
  const fresh = await freshProfile();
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

function wholeNumber(id, label) {
  const field = $(id);
  const value = Number(field.value.trim());
  if (field.value.trim() === "" || !Number.isInteger(value) || value < Number(field.min) || value > Number(field.max)) {
    throw new Error(label + " phải là số nguyên từ " + field.min + " đến " + field.max + ".");
  }
  return value;
}

async function saveProfile() {
  let glossary, context, poll, stable, fastPoll;
  try {
    if (!$("p-name").value.trim()) throw new Error("Tên profile phải có từ 1 đến 40 ký tự.");
    glossary = parseGlossary($("p-glossary").value);
    context = wholeNumber("p-context", "Ngữ cảnh");
    poll = wholeNumber("p-poll", "Thời gian quét");
    stable = wholeNumber("p-stable", "Thời gian chờ ổn định");
    fastPoll = wholeNumber("p-fast-poll", "Thời gian quét nhanh");
  } catch (error) {
    return profileMessage(error.message);
  }
  // The regions are saved by their own route while they are drawn, so start from the saved profile:
  // the copy in `activeProfile` would put the regions back to what they were when the page was loaded.
  const body = {
    ...(await freshProfile()),
    name: $("p-name").value,
    never_translate: $("p-never").value.split("\n").map((t) => t.trim()).filter(Boolean),
    glossary,
    translator_provider: $("p-provider").value.trim(),
    translator_model: $("p-model").value.trim(),
    source_language: $("p-language").value,
    context_lines: context,
    poll_ms: poll,
    stable_ms: stable,
    fast_poll_ms: fastPoll,
  };
  delete body.id;
  const response = await api("/api/profiles/" + activeProfile.id, { method: "PUT", body });
  if (!response.ok) return profileMessage(await errorText(response, "Không lưu được profile."));
  await loadProfiles();
  // A word in both lists stays as written: "Không dịch" wins over the glossary.
  const never = new Set(body.never_translate.map((w) => w.toLowerCase()));
  const clash = Object.keys(glossary).filter((term) => never.has(term.toLowerCase()));
  if (clash.length) {
    profileMessage("Đã lưu. Lưu ý: “" + clash.join("”, “") + "” cũng nằm trong danh sách không dịch (không phân biệt hoa thường), nên được giữ nguyên và từ điển không áp dụng. Xóa từ đó khỏi danh sách không dịch nếu muốn dịch theo từ điển.");
    return;
  }
  profileMessage("Đã lưu.", "ok");
}

async function showWatch() {
  refreshCaptureStatus();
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
  await stopLive();
  if (!capturing) {
    await startCapture();
    for (let i = 0; i < 20 && capturing; i++) {  // wait for the first frame (up to 4 s)
      const state = await (await api("/api/capture")).json();
      if (state.frame) break;
      await new Promise((resolve) => setTimeout(resolve, 200));
    }
  }
  if (!capturing) return;
  showPicture();
  if (regions.length === 0) {
    await stopCapture();  // nothing to read yet: release the source, keep the picture for drawing
    return regionsMessage("Kéo chuột trên ảnh để vẽ ít nhất một vùng chứa chữ, rồi bấm Bắt đầu.");
  }
  const response = await api("/api/watch", { method: "POST" });
  if (!response.ok) {
    await stopCapture();
    regionsMessage(await errorText(response, "Không bắt đầu đọc được."));
  }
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


