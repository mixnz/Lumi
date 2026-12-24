import { useState } from "react";

import { Button } from "../../components/ui";
import { useStreamEvent } from "../../hooks/useStreamEvent";
import { speechText } from "../shell/badges";
import type { SpeechStatus } from "../shell/badges";
import { QuickTest } from "./QuickTest";
import { addRow, subtitleLines, updateRow, withSkipped, withSubtitle } from "./subtitle";
import type { CaptionEvent, HistoryRow, LineEvent, SkippedEvent, SubtitleEvent } from "./subtitle";

/** The current subtitle at the bottom, and a drawer with the quick test box and the history. */
export function Dock() {
  const [subtitle, setSubtitle] = useState<SubtitleEvent | null>(null);
  const [history, setHistory] = useState<HistoryRow[]>([]);
  const [hearing, setHearing] = useState(""); // the sentence not finished yet, on top of the history
  const [open, setOpen] = useState(false);
  const [speech, setSpeech] = useState<SpeechStatus>({ state: "idle" });
  useStreamEvent<SpeechStatus>("speech", setSpeech);

  const [caption, setCaption] = useState("");

  useStreamEvent<CaptionEvent>("caption", (event) => {
    setCaption(event.text);
    setHearing(event.final ? "" : event.text);
    if (event.final) setHistory((rows) => addRow(rows, { en: event.text }));
  });
  useStreamEvent<SubtitleEvent>("subtitle", (event) => {
    setCaption("");
    setSubtitle(event);
    setHistory((rows) => withSubtitle(rows, event));
  });
  useStreamEvent<SkippedEvent>("skipped", (event) => setHistory((rows) => withSkipped(rows, event)));
  useStreamEvent<{ text: string }>("hearing", (event) => setHearing(event.text));
  useStreamEvent<LineEvent>("line", (event) => setHistory((rows) => updateRow(rows, event.line, { en: event.english })));
  useStreamEvent<{ line: number }>("audio", (event) => setHistory((rows) => updateRow(rows, event.line, { audio: true })));

  const lines = caption ? { vi: caption, en: "", failed: false } : subtitleLines(subtitle);
  return (
    <>
      <aside id="drawer" hidden={!open}>
        <QuickTest />
        <h3>Lịch sử</h3>
        <ol id="history">
          {hearing && (
            <li key="hearing">
              <div className="hearing">{hearing}</div>
            </li>
          )}
          {history.map((row) => (
            <li key={row.key}>
              <div>{row.en}</div>
              {(row.vi || row.audio) && (
                <div className="vi-line">
                  {row.audio && (
                    <span role="img" aria-label="Đã có âm thanh" title="Đã có âm thanh">
                      🔊{" "}
                    </span>
                  )}
                  {row.vi}
                </div>
              )}
              {row.note && <div className="skipped">{row.note}</div>}
            </li>
          ))}
        </ol>
      </aside>
      <footer id="dock" aria-live="polite">
        <div className="dock-text">
          <p className={lines.failed ? "vi error" : subtitle || caption ? "vi" : "vi idle"}>{lines.vi}</p>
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
