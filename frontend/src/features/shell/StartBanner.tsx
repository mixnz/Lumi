import { useEffect, useState } from "react";

import { Button } from "../../components/ui";
import { usePageState } from "../../hooks/usePageState";
import { api } from "../../lib/api";
import { announce } from "../../lib/appEvents";
import type { ComponentItem, Profile, StatusResponse } from "../../lib/types";
import { buildSteps } from "./steps";
import { useTranslatorCount } from "./useTranslatorCount";

const POLL_MS = 2000;

interface Facts {
  voiceReady: boolean;
  speechInstalled: boolean;
  regions: number;
}

function useFacts(): Facts | null {
  const [facts, setFacts] = useState<Facts | null>(null);
  useEffect(() => {
    const refresh = async () => {
      try {
        const [status, components, profile] = await Promise.all([
          api<StatusResponse>("/api/status"),
          api<{ components: ComponentItem[] }>("/api/components"),
          api<Profile>("/api/profile"),
        ]);
        setFacts({
          voiceReady: status.engine.state === "ready",
          speechInstalled: !components.components.some((c) => c.id === "speech-cpu" && c.state !== "ready"),
          regions: Array.isArray(profile.regions) ? profile.regions.length : 0,
        });
      } catch {
        // the next tick tries again
      }
    };
    void refresh();
    const timer = setInterval(refresh, POLL_MS);
    return () => clearInterval(timer);
  }, []);
  return facts;
}

/** The checklist shown until voice, translation and a region are set up. */
export function StartBanner() {
  const facts = useFacts();
  const translators = useTranslatorCount();
  const view = usePageState("view", "view-changed");
  if (!facts || translators === null) return null;

  const steps = buildSteps({ ...facts, translators, settingsOpen: view === "settings" });
  if (steps.every((step) => step.done)) return null;

  return (
    <section id="banner" className="banner">
      <strong>Cần làm trước khi dùng:</strong>
      <ol id="start-steps">
        {steps.map((step) => (
          <li key={step.text} className={step.done ? "done" : "todo"}>
            {(step.done ? "✓ " : "") + step.text}
            {!step.done && step.action && (
              <>
                {" "}
                <Button onClick={() => (step.action === "open-settings" ? announce("open-settings") : announce("open-profile", { regions: true }))}>{step.actionText}</Button>
              </>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
