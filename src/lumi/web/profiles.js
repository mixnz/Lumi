"use strict";
// Profiles (separate settings per setup) and the screen-reading switch.
// Uses `$` from app.js and `api`, `errorText`, `loadRegions` from capture.js.

window.addEventListener("lumi:components-changed", () => loadSources()); // the OCR engine list may have changed
window.addEventListener("lumi:profile-saved", loadProfiles);
window.addEventListener("lumi:profile-add", () => createProfile(false));
window.addEventListener("lumi:run-toggle", runToggle);
window.addEventListener("lumi:open-profile", (event) => {
  const { id, regions: openRegions } = event.detail || {};
  showProfileView();
  if (openRegions) showSub("regions");
  if (id && id !== activeProfileId) switchProfile(id);
});
window.addEventListener("lumi:profile-copy", () => createProfile(true));
window.addEventListener("lumi:profile-delete", deleteProfile);

function profileMessage(text, kind) {
  showMessage($("p-message"), text, kind);
}

let activeProfile = null;
let profileList = [];
let activeProfileId = "";

function showProfile(profile) {
  activeProfile = profile;
  $("profile-title").textContent = profile.name;
  profileMessage("");
}

async function loadProfiles() {
  const data = await (await api("/api/profiles")).json();
  profileList = data.profiles;
  activeProfileId = data.active;
  const profile = await (await api("/api/profile")).json();
  showProfile(profile);
  window.dispatchEvent(new CustomEvent("lumi:profile-changed"));  // the React forms read the profile again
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

// The badge and the Start button are drawn by the React part; it is told to look again.
async function showWatch() {
  refreshCaptureStatus();
  window.dispatchEvent(new CustomEvent("lumi:watch-changed"));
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
  await loadProfiles();
  setInterval(showWatch, 3000);
}


