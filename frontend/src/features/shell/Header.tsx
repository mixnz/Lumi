import { useEffect, useState } from "react";

import { Button } from "../../components/ui";
import { usePageState } from "../../hooks/usePageState";
import { eventStream } from "../../lib/events";
import { showSettingsView, toggleRun } from "../page/pageController";
import { PROFILE_LABELS } from "../voice/VoiceCard";
import { useEngine } from "../voice/useEngine";
import { ProfileMenu } from "./ProfileMenu";
import { pageStatus } from "./status";
import { StatusButton } from "./StatusButton";
import { useStartSteps } from "./useStartSteps";
import { useTranslators } from "./useTranslators";
import type { Translators } from "./useTranslators";
import { useWatch } from "./useWatch";

/** null until the first connection, so opening the page does not claim the connection is lost. */
function useConnected(): boolean | null {
  const [connected, setConnected] = useState<boolean | null>(null);
  useEffect(() => eventStream().onStatus((now) => setConnected((before) => (now ? true : before === null ? null : false))), []);
  return connected;
}

function voiceChip(state: string, profile: string | null): { text: string; warn: boolean } {
  if (state === "ready") return { text: (PROFILE_LABELS[profile ?? ""] ?? profile ?? "").replace(/ \(.*\)$/, ""), warn: false };
  if (state === "loading") return { text: "Đang nạp…", warn: false };
  return { text: state === "failed" ? "Lỗi" : "Chưa nạp", warn: true };
}

function translatorChip(translators: Translators | null): { text: string; warn: boolean } {
  if (!translators) return { text: "…", warn: false };
  if (translators.count === 0) return { text: "Chưa chọn", warn: true };
  return { text: translators.count > 1 ? `${translators.count} mô hình` : translators.name, warn: false };
}

function Chip({ label, value, onClick }: { label: string; value: { text: string; warn: boolean }; onClick: () => void }) {
  return (
    <Button onClick={onClick}>
      <span className="chip-key">{label}</span> <span className={value.warn ? "chip-warn" : "chip-value ellipsis"}>{value.text}</span>
    </Button>
  );
}

/** Logo, profile menu, status, voice, translator, settings and Start / Stop. */
export function Header() {
  const watch = useWatch();
  const capture = usePageState("capture");
  const input = usePageState("input");
  const { status: engine } = useEngine();
  const translators = useTranslators();
  const steps = useStartSteps(engine, translators?.count ?? null);
  const connected = useConnected();
  const status = pageStatus({
    connected,
    watch,
    engineError: engine.error,
    pending: steps ? steps.filter((step) => !step.done).length : null,
    capture,
    input,
  });

  return (
    <header id="header">
      <div className="logo">
        Lu<span>mi</span>
      </div>
      <ProfileMenu />
      <span className="sp" />
      <StatusButton status={status} steps={steps} />
      <Chip label="Giọng" value={voiceChip(engine.state, engine.profile)} onClick={() => showSettingsView("voice")} />
      <Chip label="Dịch" value={translatorChip(translators)} onClick={() => showSettingsView("translate")} />
      <Button variant="ghost" icon="settings" aria-label="Thiết lập chung" title="Thiết lập chung" onClick={() => showSettingsView()} />
      <Button variant={watch.watching ? "secondary" : "primary"} className={watch.watching ? "stop" : ""} icon={watch.watching ? "stop" : "play"} onClick={toggleRun}>
        {watch.watching ? "Dừng" : "Bắt đầu"}
      </Button>
    </header>
  );
}
