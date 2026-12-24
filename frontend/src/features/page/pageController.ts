import { api, errorMessage } from "../../lib/api";
import { setPageState } from "../../lib/pageState";
import type { Sub } from "../../lib/pageState";
import type { Profile } from "../../lib/types";
import { capture } from "../regions/captureController";

const WATCH_POLL_MS = 3000;
const SUBS: Sub[] = ["regions", "glossary", "advanced"];

let activeProfile: Profile | null = null;
let activeProfileId = "";

function send(name: string, detail?: unknown): void {
  window.dispatchEvent(new CustomEvent("lumi:" + name, { detail }));
}

function profileMessage(text: string): void {
  send("profile-message", { text });
}

export function showProfileView(): void {
  setPageState("view", "profile");
}

export function showSettingsView(): void {
  void capture.stopLive();
  setPageState("view", "settings");
}

export function showSub(name: string): void {
  setPageState("sub", SUBS.includes(name as Sub) ? (name as Sub) : "regions");
}

/** Reads the active profile and everything that follows it: its regions, the source list and the picture. */
export async function loadProfiles(): Promise<void> {
  const data = await api<{ active: string }>("/api/profiles");
  activeProfileId = data.active;
  const profile = await api<Profile>("/api/profile");
  activeProfile = profile;
  send("profile-changed"); // the forms and the sidebar read the profile again
  await capture.loadRegions();
  await capture.loadSources();
  if (!capture.getState().capturing) capture.selectSavedSource(String(profile.source ?? ""));
  capture.ensurePicture();
  await capture.refresh();
}

export async function switchProfile(id: string): Promise<void> {
  await capture.stopRun(); // another game or app: its own source is chosen below
  try {
    await api(`/api/profiles/${id}/activate`, { method: "POST", body: {} });
  } catch (error) {
    profileMessage(errorMessage(error, "Không chuyển được profile."));
  }
  await loadProfiles();
}

export async function createProfile(copy: boolean): Promise<void> {
  const suggestion = copy && activeProfile ? activeProfile.name + " (bản sao)" : "Profile mới";
  const name = window.prompt("Tên profile:", suggestion);
  if (!name) return;
  try {
    const created = await api<{ id: string }>("/api/profiles", { method: "POST", body: { name, ...(copy && activeProfile ? { copy_from: activeProfile.id } : {}) } });
    await switchProfile(created.id);
  } catch (error) {
    profileMessage(errorMessage(error, "Không tạo được profile."));
  }
}

export async function deleteProfile(): Promise<void> {
  if (!activeProfile || !window.confirm(`Xóa profile “${activeProfile.name}”?`)) return;
  try {
    await api(`/api/profiles/${activeProfile.id}`, { method: "DELETE" });
  } catch (error) {
    profileMessage(errorMessage(error, "Không xóa được profile."));
  }
  await loadProfiles();
}

function listen(name: string, handler: (detail: any) => void): void {
  window.addEventListener("lumi:" + name, (event) => handler((event as CustomEvent).detail));
}

/**
 * Wires the page together: the React parts ask for things with ``lumi:*`` events (open a view or a tab, switch,
 * add, copy or delete a profile, Start / Stop) and this does them. Call once, after the parts are mounted.
 */
export function startPageController(): void {
  listen("open-settings", showSettingsView);
  listen("open-sub", showSub);
  listen("open-profile", (detail: { id?: string; regions?: boolean } | null) => {
    showProfileView();
    if (detail?.regions) showSub("regions");
    if (detail?.id && detail.id !== activeProfileId) void switchProfile(detail.id);
  });
  listen("profile-saved", () => void loadProfiles());
  listen("profile-add", () => void createProfile(false));
  listen("profile-copy", () => void createProfile(true));
  listen("profile-delete", () => void deleteProfile());
  listen("run-toggle", () => void capture.runToggle(showProfileView));
  listen("components-changed", () => void capture.loadSources()); // the OCR engine list may have changed

  void loadProfiles();
  void capture.loadCaptureStatus();
  setInterval(() => void capture.refresh(), WATCH_POLL_MS);
}
