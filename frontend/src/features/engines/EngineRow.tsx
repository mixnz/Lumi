import { useState } from "react";

import { Badge, Button, Switch } from "../../components/ui";
import type { Kind } from "../../components/ui";
import type { EngineEntry, TranslatorInfo } from "../../lib/types";
import { EntryEditor } from "./EntryEditor";
import type { useEngines } from "./useEngines";

const LOCAL_STATE = { stopped: "Đang tắt", starting: "Đang nạp…", running: "Đang chạy", failed: "Lỗi" } as const;

export function localBadge(state: EngineEntry["state"]): { text: string; kind: Kind } {
  const known = state ?? "stopped";
  return { text: LOCAL_STATE[known] ?? known, kind: known === "running" ? "ok" : known === "failed" ? "bad" : "" };
}

/** What tells one row from another: provider, model, the end of the key and a server address. */
function describe(entry: EngineEntry, info: TranslatorInfo | undefined): string {
  if (entry.kind === "local") return "chạy trên máy này · dùng GPU, tốn thêm VRAM của game";
  const parts = [entry.provider, entry.model || info?.default_model, entry.has_key ? `khóa ${entry.key_hint}` : "", entry.base_url];
  return parts.filter(Boolean).join(" · ");
}

/** One translator: translate and cache switches, its server (a model of this PC), a test, and "Sửa". */
export function EngineRow({ entry, info, actions }: { entry: EngineEntry; info: TranslatorInfo | undefined; actions: ReturnType<typeof useEngines> }) {
  const [editing, setEditing] = useState(false);
  const local = entry.kind === "local";
  const badge = local ? localBadge(entry.state) : null;
  const up = entry.state === "running" || entry.state === "starting";

  return (
    <>
      <div className="setting-row">
        <div className="inline-switch">
          <Switch label={`Dùng để dịch: ${entry.label}`} checked={entry.enabled} onChange={(enabled) => void actions.patch(entry, { enabled }, "Đã lưu")} />
          <span className="muted small">Dịch</span>
        </div>
        <div className="setting-text">
          <div>{entry.label}</div>
          <div className="muted small">{describe(entry, info)}</div>
          {local && entry.error && <div className="field-error">{entry.error}</div>}
        </div>
        {badge && <Badge kind={badge.kind}>{badge.text}</Badge>}
        {local && (
          <Button title="Bật hoặc tắt máy chủ của mô hình này" onClick={() => void actions.toggleLocal(entry)}>
            {up ? "Tắt" : entry.state === "failed" ? "Chạy lại" : "Bật"}
          </Button>
        )}
        <div className="inline-switch" title="Nhớ bản dịch của dòng này">
          <Switch label={`Cache: ${entry.label}`} checked={entry.cache} onChange={(cache) => void actions.patch(entry, { cache }, "Đã lưu")} />
          <span className="muted small">Cache</span>
        </div>
        <Button
          variant="ghost"
          title={local ? "Dịch thử một câu ngắn (mô hình phải đang chạy)" : "Dịch thử một câu ngắn (tốn một lượt gọi)"}
          disabled={local && entry.state !== "running"}
          onClick={() => void actions.test(entry)}
        >
          Thử
        </Button>
        {!local && (
          <Button className="edit-slot" aria-expanded={editing} onClick={() => setEditing(!editing)}>
            {editing ? "Đóng" : "Sửa"}
          </Button>
        )}
        {local && <span className="edit-slot" />}
      </div>
      {editing && <EntryEditor entry={entry} info={info} actions={actions} />}
    </>
  );
}
