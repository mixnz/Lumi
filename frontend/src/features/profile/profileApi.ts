import { api } from "../../lib/api";
import type { Profile } from "../../lib/types";

export function freshProfile(): Promise<Profile> {
  return api<Profile>("/api/profile");
}

/**
 * The source belongs to the profile (one profile per game or app). The profile is read again first:
 * the regions are saved by their own route, so an older copy would put them back.
 */
export async function saveProfileSource(source: string): Promise<void> {
  const fresh = await freshProfile();
  if (fresh.source === source) return;
  const { id, ...body } = fresh;
  await api(`/api/profiles/${id}`, { method: "PUT", body: { ...body, source } });
}
