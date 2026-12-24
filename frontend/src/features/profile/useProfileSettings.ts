import { useCallback, useEffect, useRef, useState } from "react";

import type { Kind } from "../../components/ui";
import { usePageState } from "../../hooks/usePageState";
import { api, errorMessage } from "../../lib/api";
import { useServerState } from "../../lib/serverState";
import type { EnginesView, Language, Profile } from "../../lib/types";
import { loadProfiles } from "../page/pageController";
import { applyDraft, clashNotice, draftFrom } from "./draft";
import type { Draft } from "./draft";

type Show = (text: string, kind?: Kind) => void;

/** The active profile's glossary and advanced settings: loaded, edited as a draft, saved. */
export function useProfileSettings(show: Show) {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [languages, setLanguages] = useState<Language[]>([]);
  const [engines, setEngines] = useState<EnginesView | null>(null);
  const shownId = useRef("");

  const load = useCallback(async () => {
    try {
      const [current, list, translators] = await Promise.all([
        api<Profile>("/api/profile"),
        api<{ languages: Language[] }>("/api/profiles"),
        api<EnginesView>("/api/engines"),
      ]);
      setProfile(current);
      setDraft(draftFrom(current));
      setLanguages(list.languages);
      setEngines(translators);
      if (current.id !== shownId.current) show(""); // a message about another profile is out of date
      shownId.current = current.id;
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

  const save = async () => {
    if (!profile || !draft) return;
    try {
      const fresh = await api<Profile>("/api/profile"); // regions may have changed since the page loaded
      const { body, clash } = applyDraft(fresh, draft);
      await api(`/api/profiles/${fresh.id}`, { method: "PUT", body });
      void loadProfiles();
      if (clash.length) show(clashNotice(clash));
      else show("Đã lưu.", "ok");
    } catch (error) {
      show(error instanceof Error && !("status" in error) ? error.message : errorMessage(error, "Không lưu được profile."));
    }
  };

  return { profile, draft, setDraft, languages, engines, save };
}
