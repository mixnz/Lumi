import { useState } from "react";

import { Button, Field, TextInput } from "../../components/ui";
import type { EngineEntry, TranslatorInfo } from "../../lib/types";
import type { useEngines } from "./useEngines";

/** Name, model, key and address of a saved key or server. */
export function EntryEditor({ entry, info, actions }: { entry: EngineEntry; info: TranslatorInfo | undefined; actions: ReturnType<typeof useEngines> }) {
  const [label, setLabel] = useState(entry.label);
  const [model, setModel] = useState(entry.model);
  const [key, setKey] = useState("");
  const [url, setUrl] = useState(entry.base_url);
  const noKey = !!info?.local;

  const save = async () => {
    const body: Record<string, unknown> = { label, model, base_url: url };
    if (key.trim()) body.api_key = key.trim();
    if (await actions.patch(entry, body, "Đã lưu " + entry.label)) setKey("");
  };

  return (
    <div className="setting-extra">
      <Field label="Tên">
        <TextInput label="Tên" value={label} onChange={(event) => setLabel(event.target.value)} />
      </Field>
      <Field label="Model">
        <TextInput label="Model" placeholder={info?.default_model || "tên model"} value={model} onChange={(event) => setModel(event.target.value)} />
      </Field>
      <Field label="Khóa API">
        <input
          type="password"
          autoComplete="off"
          aria-label="Khóa API"
          disabled={noKey}
          placeholder={entry.has_key ? "đã lưu " + entry.key_hint : noKey ? "không cần" : "dán khóa API"}
          value={key}
          onChange={(event) => setKey(event.target.value)}
        />
      </Field>
      <Field label="Địa chỉ">
        <TextInput label="Địa chỉ" placeholder={info?.default_base_url || "http://…/v1"} value={url} onChange={(event) => setUrl(event.target.value)} />
      </Field>
      <span className="sp" />
      <Button variant="primary" onClick={() => void save()}>
        Lưu
      </Button>
      <Button variant="danger" icon="trash" onClick={() => void actions.remove(entry)}>
        Xóa
      </Button>
    </div>
  );
}
