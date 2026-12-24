import { useEffect, useState } from "react";

import { usePageState } from "../../hooks/usePageState";
import { api } from "../../lib/api";
import { useServerState } from "../../lib/serverState";
import type { EngineStatus, Profile } from "../../lib/types";
import { buildSteps } from "./steps";
import type { StartStep } from "./steps";

/**
 * The setup steps, or null until the facts are known. Voice and components are pushed by the server; the
 * regions are read again when something changed.
 */
export function useStartSteps(engine: EngineStatus, translators: number | null): StartStep[] | null {
  const components = useServerState((state) => state?.components);
  const revision = useServerState((state) => state?.revision);
  const version = usePageState("profileVersion");
  const [regions, setRegions] = useState<number | null>(null);
  const input = usePageState("input");

  useEffect(() => {
    api<Profile>("/api/profile").then(
      (profile) => setRegions(Array.isArray(profile.regions) ? profile.regions.length : 0),
      () => undefined,
    );
  }, [revision, version]);

  if (!components || regions === null || translators === null) return null;
  return buildSteps({
    voiceReady: engine.state === "ready",
    speechInstalled: !components.some((c) => c.id === "speech-cpu" && c.state !== "ready"),
    translators,
    regions,
    input,
    listenInstalled: !components.some((c) => c.id === "listen" && c.state !== "ready"), // the other recognizer says so when started
  });
}
