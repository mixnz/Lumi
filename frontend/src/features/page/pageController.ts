import { api, errorMessage } from "../../lib/api";
import { pageState, profileLoaded, sendNote, setPageState } from "../../lib/pageState";
import type { SettingsTab, Sub } from "../../lib/pageState";
import { serverState, subscribeServerState } from "../../lib/serverState";
import type { Profile } from "../../lib/types";
import { capture } from "../regions/captureController";

let activeProfile: Profile | null = null;
let activeProfileId = "";

export function showProfileView(): void {
  setPageState("view", "profile");
}

export function showSettingsView(tab?: SettingsTab): void {
  void capture.stopLive();
  if (tab) setPageState("settingsTab", tab);
  setPageState("view", "settings");
}

export function showSub(sub: Sub): void {
  setPageState("sub", sub);
}

/** Shows a profile; ``id`` switches to it, ``regions`` opens its regions tab. */
export function openProfile({ id, regions }: { id?: string; regions?: boolean }): void {
  showProfileView();
  if (regions) showSub("regions");
  if (id && id !== activeProfileId) void switchProfile(id);
}

/** The Start / Stop button. */
export function toggleRun(): void {
  void capture.runToggle(showProfileView);
}

/** Reads the active profile and everything that follows it: its regions, the source list and the picture. */
export async function loadProfiles(): Promise<void> {
  const data = await api<{ active: string }>("/api/profiles");
  activeProfileId = data.active;
  const profile = await api<Profile>("/api/profile");
  activeProfile = profile;
  profileLoaded(); // the forms and the sidebar read the profile again
  capture.setProfileInput(profile.input ?? "screen", !!profile.skip_backlog, !!profile.captions_only, profile.recognizer ?? "parakeet");
  await capture.loadRegions();
  await capture.loadSources();
  if (!capture.getState().capturing) capture.selectSavedSource(String(profile.source ?? ""));
  capture.ensurePicture();
  await capture.refreshCaptureStatus().catch(() => undefined);
}

/** Unsaved glossary text is lost when the profile changes: ask first. */
function mayDiscard(): boolean {
  if (pageState().glossaryDirty && !window.confirm("Từ điển chưa lưu. Đổi profile và bỏ phần đang sửa?")) return false;
  setPageState("glossaryDirty", false);
  return true;
}

export async function switchProfile(id: string): Promise<void> {
  if (!mayDiscard()) return;
  sendNote(""); // what was said about the last action is out of date
  capture.dismissUndo(); // a region of this profile must not be put into the next one
  await capture.stopRun(); // another game or app: its own source is chosen below
  try {
    await api(`/api/profiles/${id}/activate`, { method: "POST", body: {} });
  } catch (error) {
    sendNote(errorMessage(error, "Không chuyển được profile."));
  }
  await loadProfiles();
}

export async function renameProfile(): Promise<void> {
  if (!activeProfile) return;
  const name = window.prompt("Tên profile:", activeProfile.name)?.trim();
  if (!name) return;
  try {
    const { id, ...fresh } = await api<Profile>("/api/profile"); // regions may have changed since the page loaded
    await api(`/api/profiles/${id}`, { method: "PUT", body: { ...fresh, name } });
  } catch (error) {
    sendNote(errorMessage(error, "Không đổi tên được."));
  }
  await loadProfiles();
}

export async function createProfile(copy: boolean): Promise<void> {
  if (!mayDiscard()) return;
  const suggestion = copy && activeProfile ? activeProfile.name + " (bản sao)" : "Profile mới";
  const name = window.prompt("Tên profile:", suggestion);
  if (!name) return;
  try {
    const created = await api<{ id: string }>("/api/profiles", { method: "POST", body: { name, ...(copy && activeProfile ? { copy_from: activeProfile.id } : {}) } });
    await switchProfile(created.id);
  } catch (error) {
    sendNote(errorMessage(error, "Không tạo được profile."));
  }
}

export async function deleteProfile(): Promise<void> {
  if (!activeProfile || !window.confirm(`Xóa profile “${activeProfile.name}”?`)) return;
  try {
    await api(`/api/profiles/${activeProfile.id}`, { method: "DELETE" });
  } catch (error) {
    sendNote(errorMessage(error, "Không xóa được profile."));
  }
  await loadProfiles();
}

/** What the page does by itself when the server's state changes. Returns the function that stops it. */
function followServer(): () => void {
  let components: string | null = null;
  return subscribeServerState(() => {
    const state = serverState();
    if (!state) return;
    // A capture that ended by itself (the window was closed). Asking again rules out a state that is older.
    if (!state.capture.running) void capture.refreshCaptureStatus().catch(() => undefined);
    const next = JSON.stringify(state.components);
    if (components !== null && next !== components) void capture.loadSources(); // the OCR engine list may have changed
    components = next;
  });
}

/** Loads the page's data and follows the server. Call once; returns the function that stops following. */
export function startPageController(): () => void {
  const stop = followServer();
  void loadProfiles();
  void capture.loadCaptureStatus();
  return stop;
}
