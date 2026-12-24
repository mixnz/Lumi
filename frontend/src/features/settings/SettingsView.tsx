import { Button } from "../../components/ui";
import { usePageState } from "../../hooks/usePageState";
import { setPageState } from "../../lib/pageState";
import type { SettingsTab } from "../../lib/pageState";
import { CacheCard } from "../cache/CacheCard";
import { ComponentsCard } from "../components/ComponentsCard";
import { DeveloperCard } from "../developer/DeveloperCard";
import { DuckingCard } from "../ducking/DuckingCard";
import { EnginesCard } from "../engines/EnginesCard";
import { HotkeysCard } from "../hotkeys/HotkeysCard";
import { OverlayCard } from "../overlay/OverlayCard";
import { openProfile } from "../page/pageController";
import { useProfileList } from "../shell/useProfileList";
import { SpeechServerCard } from "../speechServer/SpeechServerCard";
import { VoiceCard } from "../voice/VoiceCard";

const TABS: { tab: SettingsTab; label: string; content: React.ReactNode }[] = [
  {
    tab: "translate",
    label: "Dịch",
    content: (
      <>
        <EnginesCard />
        <CacheCard />
      </>
    ),
  },
  {
    tab: "voice",
    label: "Giọng đọc",
    content: (
      <>
        <VoiceCard />
        <SpeechServerCard />
        <DuckingCard />
      </>
    ),
  },
  {
    tab: "general",
    label: "Chung",
    content: (
      <>
        <OverlayCard />
        <HotkeysCard />
        <DeveloperCard />
      </>
    ),
  },
  { tab: "extra", label: "Tải thêm", content: <ComponentsCard /> },
];

/** The general settings, one tab at a time. Every tab stays mounted: a download keeps being followed. */
export function SettingsView() {
  const current = usePageState("settingsTab");
  const { profiles, active } = useProfileList();
  const profile = profiles.find((p) => p.id === active)?.name ?? "Profile";

  return (
    <>
      <div className="tabs">
        <Button variant="ghost" icon="back" onClick={() => openProfile({})}>
          <span className="ellipsis">{profile}</span>
        </Button>
        <span className="tabs-sep" />
        <div className="tabs-list" role="tablist">
          {TABS.map(({ tab, label }) => (
            <button key={tab} type="button" role="tab" className="tab" aria-selected={tab === current} onClick={() => setPageState("settingsTab", tab)}>
              {label}
            </button>
          ))}
        </div>
      </div>
      <div className="page">
        <div className="column">
          {TABS.map(({ tab, content }) => (
            <div key={tab} id={`settings-${tab}`} hidden={tab !== current}>
              {content}
            </div>
          ))}
        </div>
      </div>
    </>
  );
}
