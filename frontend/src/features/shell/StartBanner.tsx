import { useEffect, useState } from "react";

import { Button } from "../../components/ui";
import { usePageState } from "../../hooks/usePageState";
import { api } from "../../lib/api";
import { useServerState } from "../../lib/serverState";
import type { Profile } from "../../lib/types";
import { openProfile, showSettingsView } from "../page/pageController";
import { useEngine } from "../voice/useEngine";
import { buildSteps } from "./steps";
import { useTranslatorCount } from "./useTranslatorCount";

interface Facts {
  voiceReady: boolean;
  speechInstalled: boolean;
  regions: number;
}

/** Voice and components are pushed by the server; the regions are read again when something changed. */
function useFacts(): Facts | null {
  const { status: engine } = useEngine();
  const components = useServerState((state) => state?.components);
  const revision = useServerState((state) => state?.revision);
  const version = usePageState("profileVersion");
  const [regions, setRegions] = useState<number | null>(null);
  useEffect(() => {
    api<Profile>("/api/profile").then(
      (profile) => setRegions(Array.isArray(profile.regions) ? profile.regions.length : 0),
      () => undefined,
    );
  }, [revision, version]);
  if (!components || regions === null) return null;
  return {
    voiceReady: engine.state === "ready",
    speechInstalled: !components.some((c) => c.id === "speech-cpu" && c.state !== "ready"),
    regions,
  };
}

/** The checklist shown until voice, translation and a region are set up. */
export function StartBanner() {
  const facts = useFacts();
  const translators = useTranslatorCount();
  const view = usePageState("view");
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
                <Button onClick={() => (step.action === "open-settings" ? showSettingsView() : openProfile({ regions: true }))}>{step.actionText}</Button>
              </>
            )}
          </li>
        ))}
      </ol>
    </section>
  );
}
