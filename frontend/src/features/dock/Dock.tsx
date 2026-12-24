import { useState } from "react";

import { Button } from "../../components/ui";
import { useStreamEvent } from "../../hooks/useStreamEvent";
import { speechText } from "../shell/badges";
import type { SpeechStatus } from "../shell/badges";
import { QuickTest } from "./QuickTest";
import { pushHistory, skippedHistory, subtitleHistory, subtitleLines } from "./subtitle";
import type { HistoryItem, SkippedEvent, SubtitleEvent } from "./subtitle";

/** The current subtitle at the bottom, and a drawer with the quick test box and the history. */
export function Dock() {
  const [subtitle, setSubtitle] = useState<SubtitleEvent | null>(null);
  const [history, setHistory] = useState<HistoryItem[]>([]);
  const [open, setOpen] = useState(false);
  const [speech, setSpeech] = useState<SpeechStatus>({ state: "idle" });
  useStreamEvent<SpeechStatus>("speech", setSpeech);

  useStreamEvent<SubtitleEvent>("subtitle", (event) => {
    setSubtitle(event);
    setHistory((items) => pushHistory(items, subtitleHistory(event)));
  });
  useStreamEvent<SkippedEvent>("skipped", (event) => setHistory((items) => pushHistory(items, skippedHistory(event))));

  const lines = subtitleLines(subtitle);
  return (
    <>
      <aside id="drawer" hidden={!open}>
        <QuickTest />
        <h3>Lịch sử</h3>
        <ol id="history">
          {history.map((item, index) => (
            <li key={history.length - index}>
              {item.map((line, position) => (
                <div key={position} className={line.className}>
                  {line.text}
                </div>
              ))}
            </li>
          ))}
        </ol>
      </aside>
      <footer id="dock" aria-live="polite">
        <div className="dock-text">
          <p className={lines.failed ? "vi error" : subtitle ? "vi" : "vi idle"}>{lines.vi}</p>
          <p className="en">{lines.en}</p>
        </div>
        {speechText(speech) && <span className="badge ok">{speechText(speech)}</span>}
        <Button variant="ghost" icon="list" aria-expanded={open} onClick={() => setOpen(!open)}>
          Lịch sử và thử câu
        </Button>
      </footer>
    </>
  );
}
