import { useCallback, useEffect, useState } from "react";

import { Message } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { usePageState } from "../../hooks/usePageState";
import { api } from "../../lib/api";
import type { Sub } from "../../lib/pageState";
import type { Profile, StatusResponse } from "../../lib/types";
import { showSub } from "../page/pageController";

const TABS: { sub: Sub; label: string }[] = [
  { sub: "regions", label: "Vùng đọc" },
  { sub: "glossary", label: "Từ điển" },
  { sub: "advanced", label: "Nâng cao" },
];

/** The profile's name, its three tabs, and the page's notes about the profile (for example a provider that cannot be used). */
export function ProfileHead() {
  const [name, setName] = useState("Profile");
  const sub = usePageState("sub");
  const [message, show] = useMessage();
  // Kept apart from the notes: reading the profile again must not wipe what an action has just said.
  const [warning, setWarning] = useState("");

  const load = useCallback(async () => {
    try {
      const [profile, status] = await Promise.all([api<Profile>("/api/profile"), api<StatusResponse & { profile?: { startup_error?: string } }>("/api/status")]);
      setName(profile.name);
      setWarning(status.profile?.startup_error ? "Profile này chưa dùng được nhà cung cấp đã chọn: " + status.profile.startup_error : "");
    } catch {
      // the page loads again on the next change
    }
  }, []);

  const version = usePageState("profileVersion");
  useEffect(() => {
    void load();
  }, [load, version]);
  const note = usePageState("note");
  useEffect(() => {
    if (note.version) show(note.text);
  }, [note, show]);

  return (
    <div className="profile-head">
      <h2 id="profile-title">{name}</h2>
      <nav id="subnav">
        {TABS.map((tab) => (
          <button key={tab.sub} type="button" aria-selected={sub === tab.sub} onClick={() => showSub(tab.sub)}>
            {tab.label}
          </button>
        ))}
      </nav>
      {warning && (
        <p className="message" role="alert">
          {warning}
        </p>
      )}
      <Message message={message} />
    </div>
  );
}
