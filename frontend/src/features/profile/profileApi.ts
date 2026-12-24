import { api } from "../../lib/api";
import type { Profile } from "../../lib/types";

export function freshProfile(): Promise<Profile> {
  return api<Profile>("/api/profile");
}

/** Saves some fields of the active profile. It is read again first: the regions are saved by their own route,
 * so an older copy would put them back. */
export async function saveProfileFields(patch: Partial<Profile>): Promise<void> {
  const fresh = await freshProfile();
  if (Object.entries(patch).every(([key, value]) => fresh[key] === value)) return;
  const { id, ...body } = fresh;
  await api(`/api/profiles/${id}`, { method: "PUT", body: { ...body, ...patch } });
}

/** The source belongs to the profile (one profile per game or app). */
export function saveProfileSource(source: string): Promise<void> {
  return saveProfileFields({ source });
}
