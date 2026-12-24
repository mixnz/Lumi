import { useCallback, useEffect, useState } from "react";

import { Message } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { usePageEvent } from "../../hooks/usePageEvent";
import { usePageState } from "../../hooks/usePageState";
import { api } from "../../lib/api";
import { announce } from "../../lib/appEvents";
import type { Sub } from "../../lib/pageState";
import type { Profile, StatusResponse } from "../../lib/types";

const TABS: { sub: Sub; label: string }[] = [
  { sub: "regions", label: "Vùng đọc" },
  { sub: "glossary", label: "Từ điển" },
  { sub: "advanced", label: "Nâng cao" },
];

/** The profile's name, its three tabs, and the page's notes about the profile (for example a provider that cannot be used). */
export function ProfileHead() {
  const [name, setName] = useState("Profile");
  const sub = usePageState("sub", "sub-changed");
  const [message, show] = useMessage();

  const load = useCallback(async () => {
    try {
      const [profile, status] = await Promise.all([api<Profile>("/api/profile"), api<StatusResponse & { profile?: { startup_error?: string } }>("/api/status")]);
      setName(profile.name);
      show(status.profile?.startup_error ? "Profile này chưa dùng được nhà cung cấp đã chọn: " + status.profile.startup_error : "");
    } catch {
      // the page loads again on the next change
    }
  }, [show]);

  useEffect(() => {
    void load();
  }, [load]);
  usePageEvent("profile-changed", () => void load());
  usePageEvent<{ text: string; kind?: "ok" | "bad" | "" }>("profile-message", (detail) => show(detail.text, detail.kind));

  return (
    <div className="profile-head">
      <h2 id="profile-title">{name}</h2>
      <nav id="subnav">
        {TABS.map((tab) => (
          <button key={tab.sub} type="button" aria-selected={sub === tab.sub} onClick={() => announce("open-sub", tab.sub)}>
            {tab.label}
          </button>
        ))}
      </nav>
      <Message message={message} />
    </div>
  );
}
