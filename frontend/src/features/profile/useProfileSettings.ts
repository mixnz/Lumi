import { useCallback, useEffect, useRef, useState } from "react";

import type { Kind } from "../../components/ui";
import { usePageState } from "../../hooks/usePageState";
import { api, errorMessage } from "../../lib/api";
import { profileLoaded, setPageState } from "../../lib/pageState";
import { useServerState } from "../../lib/serverState";
import type { EnginesView, Language, Profile } from "../../lib/types";
import { applyGlossary, clashNotice, customPatch, draftFrom } from "./draft";
import type { CustomKey, Draft } from "./draft";

type Show = (text: string, kind?: Kind) => void;
export type Errors = Partial<Record<CustomKey, string>>;

const reason = (error: unknown, fallback: string) => (error instanceof Error && !("status" in error) ? error.message : errorMessage(error, fallback));

/** The active profile's glossary (saved by its button) and custom settings (each saved as it is committed). */
export function useProfileSettings(show: Show) {
  const [draft, setDraft] = useState<Draft | null>(null);
  const [languages, setLanguages] = useState<Language[]>([]);
  const [engines, setEngines] = useState<EnginesView | null>(null);
  const [errors, setErrors] = useState<Errors>({});
  const saved = useRef<Draft | null>(null); // the draft as the server has it
  const current = useRef<Draft | null>(null);
  const shownId = useRef("");
  const queue = useRef<Promise<unknown>>(Promise.resolve()); // one save at a time, each on a fresh profile
  current.current = draft;

  const load = useCallback(async () => {
    try {
      const [profile, list, translators] = await Promise.all([
        api<Profile>("/api/profile"),
        api<{ languages: Language[] }>("/api/profiles"),
        api<EnginesView>("/api/engines"),
      ]);
      const next = draftFrom(profile);
      const before = saved.current;
      const typed = current.current;
      const same = profile.id === shownId.current;
      saved.current = next;
      // Reading the same profile again must not wipe glossary text that is not saved yet.
      const dirty = same && before && typed && (typed.never !== before.never || typed.glossary !== before.glossary);
      setDraft(dirty ? { ...next, never: typed.never, glossary: typed.glossary } : next);
      setLanguages(list.languages);
      setEngines(translators);
      setErrors({}); // the fields show the saved values again
      if (!same) show(""); // a message about another profile is out of date
      shownId.current = profile.id;
    } catch (error) {
      show(errorMessage(error, "Không đọc được profile."));
    }
  }, [show]);

  const version = usePageState("profileVersion"); // another profile became active, or this one was saved
  useEffect(() => {
    void load();
  }, [load, version]);

  // Only the translators: reading the profile again here would throw away what is being edited.
  const revision = useServerState((state) => state?.revision);
  useEffect(() => {
    if (revision) api<EnginesView>("/api/engines").then(setEngines, () => undefined);
  }, [revision]);

  const dirty = !!draft && !!saved.current && (draft.never !== saved.current.never || draft.glossary !== saved.current.glossary);
  useEffect(() => setPageState("glossaryDirty", dirty), [dirty]);

  const read = (id: string) => api<Profile>(`/api/profiles/${id}`);

  const saveGlossary = () => {
    const id = shownId.current;
    queue.current = queue.current.then(async () => {
      const typed = current.current;
      if (!typed) return;
      try {
        const fresh = await read(id); // regions may have changed since the page loaded
        const { body, clash } = applyGlossary(fresh, typed);
        await api(`/api/profiles/${id}`, { method: "PUT", body });
        if (saved.current && shownId.current === id) saved.current = { ...saved.current, never: typed.never, glossary: typed.glossary };
        setDraft((now) => (now ? { ...now } : now)); // re-check what is unsaved
        if (clash.length) show(clashNotice(clash));
        else show("Đã lưu.", "ok");
      } catch (error) {
        show(reason(error, "Không lưu được profile."));
      }
    });
  };

  const commit = (key: CustomKey, value: string) => {
    const before = saved.current;
    if (!before || before[key] === value) return setErrors((now) => ({ ...now, [key]: "" }));
    let patch: Partial<Profile>;
    try {
      patch = customPatch(key, value);
    } catch (error) {
      return setErrors((now) => ({ ...now, [key]: (error as Error).message }));
    }
    setErrors((now) => ({ ...now, [key]: "" }));
    // Counted as saved from now on, so that changing it back while it is on its way is sent too.
    saved.current = { ...before, [key]: value };
    const id = shownId.current;
    queue.current = queue.current.then(async () => {
      try {
        const { id: _id, ...fresh } = await read(id);
        await api(`/api/profiles/${id}`, { method: "PUT", body: { ...fresh, ...patch } });
        show("Đã lưu.", "ok");
        if (key === "provider" || key === "model") profileLoaded(); // the warning under the tabs may change
      } catch (error) {
        if (saved.current && shownId.current === id && saved.current[key] === value) saved.current = { ...saved.current, [key]: before[key] };
        show(errorMessage(error, "Không lưu được profile."));
      }
    });
  };

  return { draft, setDraft, languages, engines, errors, saveGlossary, commit };
}
