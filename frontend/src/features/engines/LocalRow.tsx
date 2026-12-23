import { Badge, Button } from "../../components/ui";
import type { Kind } from "../../components/ui";
import type { EngineEntry } from "../../lib/types";
import { EntryTick } from "./EntryTick";

const STATE_TEXT = { stopped: "Đang tắt", starting: "Đang nạp…", running: "Đang chạy", failed: "Lỗi" } as const;

export function localBadge(state: EngineEntry["state"]): { text: string; kind: Kind } {
  const known = state ?? "stopped";
  return { text: STATE_TEXT[known] ?? known, kind: known === "running" ? "ok" : known === "failed" ? "bad" : "" };
}

/** A model that runs on this PC: its server can be switched on and off; it has no key or address. */
export function LocalRow({
  entry,
  onPatch,
  onTest,
  onToggle,
}: {
  entry: EngineEntry;
  onPatch: (body: object, done: string) => Promise<boolean>;
  onTest: () => void;
  onToggle: () => void;
}) {
  const badge = localBadge(entry.state);
  const on = entry.state === "running" || entry.state === "starting";
  return (
    <tr>
      <EntryTick title="Dùng để dịch" label={entry.label} checked={entry.enabled} onChange={(enabled) => void onPatch({ enabled }, "Đã lưu")} />
      <EntryTick title="Nhớ bản dịch" label={entry.label} checked={entry.cache} onChange={(cache) => void onPatch({ cache }, "Đã lưu")} />
      <td>{entry.label}</td>
      <td>trên máy này</td>
      <td>{entry.model}</td>
      <td>
        <Badge kind={badge.kind} title={entry.error ?? undefined}>
          {badge.text}
        </Badge>{" "}
        <Button title="Bật hoặc tắt máy chủ của mô hình này" onClick={onToggle}>
          {on ? "Tắt" : "Bật"}
        </Button>
      </td>
      <td>—</td>
      <td className="engine-actions">
        <Button title="Dịch thử một câu ngắn (mô hình phải đang chạy)" onClick={onTest}>
          Thử
        </Button>
      </td>
    </tr>
  );
}
