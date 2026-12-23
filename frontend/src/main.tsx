import type { ComponentType } from "react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { DuckingCard } from "./features/ducking/DuckingCard";
import { SpeechServerCard } from "./features/speechServer/SpeechServerCard";
import { VoiceCard } from "./features/voice/VoiceCard";

// The page (src/lumi/web/index.html) marks where each part goes: <div data-island="voice"></div>.
const ISLANDS: Record<string, ComponentType> = {
  voice: VoiceCard,
  "speech-server": SpeechServerCard,
  ducking: DuckingCard,
};

document.querySelectorAll<HTMLElement>("[data-island]").forEach((element) => {
  const Island = ISLANDS[element.dataset.island ?? ""];
  if (Island) {
    createRoot(element).render(
      <StrictMode>
        <Island />
      </StrictMode>,
    );
  }
});
