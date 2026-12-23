import type { ComponentType } from "react";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { CacheCard } from "./features/cache/CacheCard";
import { ComponentsCard } from "./features/components/ComponentsCard";
import { Dock } from "./features/dock/Dock";
import { DuckingCard } from "./features/ducking/DuckingCard";
import { EnginesCard } from "./features/engines/EnginesCard";
import { HotkeysCard } from "./features/hotkeys/HotkeysCard";
import { OverlayCard } from "./features/overlay/OverlayCard";
import { ProfileSettings } from "./features/profile/ProfileSettings";
import { ProfileHead } from "./features/shell/ProfileHead";
import { Sidebar } from "./features/shell/Sidebar";
import { StartBanner } from "./features/shell/StartBanner";
import { TopBar } from "./features/shell/TopBar";
import { SpeechServerCard } from "./features/speechServer/SpeechServerCard";
import { VoiceCard } from "./features/voice/VoiceCard";

// The page (src/lumi/web/index.html) marks where each part goes: <div data-island="voice"></div>.
const ISLANDS: Record<string, ComponentType> = {
  voice: VoiceCard,
  "speech-server": SpeechServerCard,
  ducking: DuckingCard,
  hotkeys: HotkeysCard,
  overlay: OverlayCard,
  cache: CacheCard,
  components: ComponentsCard,
  engines: EnginesCard,
  "profile-settings": ProfileSettings,
  sidebar: Sidebar,
  topbar: TopBar,
  banner: StartBanner,
  dock: Dock,
  "profile-head": ProfileHead,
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
