import { usePageState } from "../../hooks/usePageState";
import { CacheCard } from "../cache/CacheCard";
import { ComponentsCard } from "../components/ComponentsCard";
import { DuckingCard } from "../ducking/DuckingCard";
import { EnginesCard } from "../engines/EnginesCard";
import { HotkeysCard } from "../hotkeys/HotkeysCard";
import { OverlayCard } from "../overlay/OverlayCard";
import { ProfileSettings } from "../profile/ProfileSettings";
import { RegionEditor } from "../regions/RegionEditor";
import { ProfileHead } from "../shell/ProfileHead";
import { SpeechServerCard } from "../speechServer/SpeechServerCard";
import { VoiceCard } from "../voice/VoiceCard";

/** The main area: one profile (its tabs) or the general settings. Both stay mounted; the other is hidden. */
export function MainView() {
  const view = usePageState("view", "view-changed");
  return (
    <main>
      <div id="view-profile" hidden={view !== "profile"}>
        <ProfileHead />
        <RegionEditor />
        <ProfileSettings />
      </div>
      <div id="view-settings" hidden={view !== "settings"}>
        <h2>Thiết lập chung</h2>
        <VoiceCard />
        <SpeechServerCard />
        <DuckingCard />
        <HotkeysCard />
        <OverlayCard />
        <CacheCard />
        <ComponentsCard />
        <EnginesCard />
      </div>
    </main>
  );
}
