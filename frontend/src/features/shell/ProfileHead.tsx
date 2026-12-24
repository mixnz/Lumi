import { useCallback, useEffect, useState } from "react";

import { Message } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { usePageState } from "../../hooks/usePageState";
import { api } from "../../lib/api";
import type { Sub } from "../../lib/pageState";
import type { StatusResponse } from "../../lib/types";
import { showSub } from "../page/pageController";

const TABS: { sub: Sub; label: string }[] = [
  { sub: "regions", label: "Vùng đọc" },
  { sub: "glossary", label: "Từ điển" },
  { sub: "custom", label: "Tùy chỉnh" },
];

/** The profile's three tabs, and the page's notes about the profile (for example a provider that cannot be used). */
export function ProfileHead() {
  const sub = usePageState("sub");
  const [message, show] = useMessage();
  // Kept apart from the notes: reading the profile again must not wipe what an action has just said.
  const [warning, setWarning] = useState("");
  const input = usePageState("input");

  const load = useCallback(async () => {
    try {
      const status = await api<StatusResponse & { profile?: { startup_error?: string } }>("/api/status");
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
    <>
      <nav className="tabs" role="tablist">
        {TABS.map((tab) => (
          <button key={tab.sub} type="button" role="tab" className="tab" aria-selected={sub === tab.sub} onClick={() => showSub(tab.sub)}>
            {tab.sub === "regions" && input === "audio" ? "Âm thanh" : tab.label}
          </button>
        ))}
      </nav>
      <div className="note">
        {warning && (
          <p className="message" role="alert">
            {warning}
          </p>
        )}
        <Message message={message} />
      </div>
    </>
  );
}
