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
  profileMessage("");
}

async function loadProfiles() {
  const data = await (await api("/api/profiles")).json();
  const select = $("profile-select");
  select.replaceChildren(...data.profiles.map((p) => new Option(p.name, p.id)));
  select.value = data.active;
  showProfile(await (await api("/api/profile")).json());
  await loadRegions();
  await showWatch();
  const status = await (await api("/api/status")).json();
  if (status.profile.startup_error) {
    profileMessage("Profile này chưa dùng được nhà cung cấp đã chọn: " + status.profile.startup_error);
  }
}

async function switchProfile(id) {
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
  $("watch-toggle").textContent = status.watching ? "Dừng đọc màn hình" : "Bắt đầu đọc màn hình";
  return status;
}

async function toggleWatch() {
  const status = await (await api("/api/watch")).json();
  await api("/api/watch", { method: status.watching ? "DELETE" : "POST" });
  await showWatch();
}

async function initProfiles() {
  $("profile-select").addEventListener("change", (e) => switchProfile(e.target.value));
  $("profile-new").addEventListener("click", () => createProfile(false));
  $("profile-copy").addEventListener("click", () => createProfile(true));
  $("profile-delete").addEventListener("click", deleteProfile);
  $("p-save").addEventListener("click", saveProfile);
  $("watch-toggle").addEventListener("click", toggleWatch);
  await loadEngines();
  await loadProfiles();
  setInterval(showWatch, 3000);
}

initProfiles();
