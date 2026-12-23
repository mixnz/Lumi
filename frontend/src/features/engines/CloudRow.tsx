import { useState } from "react";

import { Button, TextInput } from "../../components/ui";
import type { EngineEntry, TranslatorInfo } from "../../lib/types";
import { EntryTick } from "./EntryTick";

/** A saved API key or server address: editable name, model and address, a new key can replace the saved one. */
export function CloudRow({
  entry,
  info,
  onPatch,
  onTest,
  onRemove,
}: {
  entry: EngineEntry;
  info: TranslatorInfo | undefined;
  onPatch: (body: object, done: string) => Promise<boolean>;
  onTest: () => void;
  onRemove: () => void;
}) {
  const [label, setLabel] = useState(entry.label);
  const [model, setModel] = useState(entry.model);
  const [key, setKey] = useState("");
  const [url, setUrl] = useState(entry.base_url);
  const noKey = !!info?.local;

  const save = async () => {
    const body: Record<string, unknown> = { label, model, base_url: url };
    if (key.trim()) body.api_key = key.trim();
    if (await onPatch(body, "Đã lưu " + entry.label)) setKey("");
  };

  return (
    <tr>
      <EntryTick title="Dùng để dịch" label={entry.label} checked={entry.enabled} onChange={(enabled) => void onPatch({ enabled }, "Đã lưu")} />
      <EntryTick title="Nhớ bản dịch" label={entry.label} checked={entry.cache} onChange={(cache) => void onPatch({ cache }, "Đã lưu")} />
      <td>
        <TextInput label="Tên" placeholder="tên gọi" value={label} onChange={(event) => setLabel(event.target.value)} />
      </td>
      <td>{entry.provider}</td>
      <td>
        <TextInput label="Model" placeholder={info?.default_model || "tên model"} value={model} onChange={(event) => setModel(event.target.value)} />
      </td>
      <td>
        <input
          type="password"
          autoComplete="off"
          aria-label="Khóa API"
          disabled={noKey}
          placeholder={entry.has_key ? "đã lưu " + entry.key_hint : noKey ? "không cần" : "dán khóa API"}
          value={key}
          onChange={(event) => setKey(event.target.value)}
        />
      </td>
      <td>
        <TextInput label="Địa chỉ" placeholder={info?.default_base_url || "http://…/v1"} value={url} onChange={(event) => setUrl(event.target.value)} />
      </td>
      <td className="engine-actions">
        <Button onClick={() => void save()}>Lưu</Button>
        <Button title="Dịch thử một câu ngắn bằng dòng này (tốn một lượt gọi)" onClick={onTest}>
          Thử
        </Button>
        <Button onClick={onRemove}>Xóa</Button>
      </td>
    </tr>
  );
}
