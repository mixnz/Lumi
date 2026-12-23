import { useEffect, useState } from "react";

import { Badge, Button } from "../../components/ui";
import { usePageState } from "../../hooks/usePageState";
import { useStreamEvent } from "../../hooks/useStreamEvent";
import { announce } from "../../lib/appEvents";
import { eventStream } from "../../lib/events";
import { engineBadge } from "../voice/VoiceCard";
import { useEngine } from "../voice/useEngine";
import { captureBadge, connectionBadge, speechBadge, translatorBadge, watchBadge } from "./badges";
import type { SpeechStatus } from "./badges";
import { useTranslatorCount } from "./useTranslatorCount";
import { useWatch } from "./useWatch";

function useConnected(): boolean {
  const [connected, setConnected] = useState(false);
  useEffect(() => eventStream().onStatus(setConnected), []);
  return connected;
}

/** Start / Stop, and the badges for reading, capture, voice, translation, speech queue and connection. */
export function TopBar() {
  const watch = useWatch();
  const capture = usePageState("capture", "capture-changed");
  const { status: engine } = useEngine();
  const translators = useTranslatorCount();
  const [speech, setSpeech] = useState<SpeechStatus>({ state: "idle" });
  useStreamEvent<SpeechStatus>("speech", setSpeech);
  const connected = useConnected();

  const badges = {
    watch: watchBadge(watch),
    capture: captureBadge(capture),
    engine: engineBadge(engine),
    translator: translatorBadge(translators),
    speech: speechBadge(speech),
    connection: connectionBadge(connected),
  };
  const openSettings = () => announce("open-settings");

  return (
    <header id="topbar">
      <Button primary className={watch.watching ? "big running" : "big"} onClick={() => announce("run-toggle")}>
        {watch.watching ? "■ Dừng" : "▶ Bắt đầu"}
      </Button>
      <Badge kind={badges.watch.kind}>{badges.watch.text}</Badge>
      <Badge kind={badges.capture.kind}>{badges.capture.text}</Badge>
      <span className="grow" />
      <Badge kind={badges.engine.kind} title="Giọng đọc" onClick={openSettings}>
        {badges.engine.text}
      </Badge>
      <Badge kind={badges.translator.kind} title="Engine dịch" onClick={openSettings}>
        {badges.translator.text}
      </Badge>
      <Badge kind={badges.speech.kind}>{badges.speech.text}</Badge>
      <Badge kind={badges.connection.kind}>{badges.connection.text}</Badge>
    </header>
  );
}
