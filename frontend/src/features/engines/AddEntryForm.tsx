import { useState } from "react";

import { Button, Row, Select } from "../../components/ui";
import type { TranslatorInfo } from "../../lib/types";

/** Add an API key or a server address as a new translator row. */
export function AddEntryForm({ translators, onAdd }: { translators: TranslatorInfo[]; onAdd: (body: object) => Promise<boolean> }) {
  const [provider, setProvider] = useState("");
  const [label, setLabel] = useState("");
  const [key, setKey] = useState("");
  const [model, setModel] = useState("");
  const [url, setUrl] = useState("");

  const chosen = translators.find((t) => t.name === provider) ?? translators[0];
  const options = translators.map((t) => ({ value: t.name, label: t.name + (t.local ? " (máy chủ)" : "") }));

  const add = async () => {
    const body = { provider: chosen?.name ?? "", label, api_key: key.trim(), model, base_url: url };
    if (await onAdd(body)) {
      setLabel("");
      setKey("");
      setModel("");
      setUrl("");
    }
  };

  return (
    <>
      <h3>Thêm khóa API hoặc máy chủ</h3>
      <Row>
        <label className="inline-field">
          Nhà cung cấp <Select options={options} value={chosen?.name ?? ""} onChange={(event) => setProvider(event.target.value)} />
        </label>
        <label className="inline-field">
          Tên <input type="text" autoComplete="off" placeholder="ví dụ Gemini 1" value={label} onChange={(event) => setLabel(event.target.value)} />
        </label>
        <label className="inline-field">
          Khóa{" "}
          <input
            type="password"
            autoComplete="off"
            disabled={!!chosen?.local}
            placeholder={chosen?.local ? "không cần khóa" : "dán khóa API"}
            value={key}
            onChange={(event) => setKey(event.target.value)}
          />
        </label>
      </Row>
      <Row>
        <label className="inline-field">
          Model{" "}
          <input
            type="text"
            autoComplete="off"
            placeholder={chosen?.default_model ? "mặc định: " + chosen.default_model : "tên model"}
            value={model}
            onChange={(event) => setModel(event.target.value)}
          />
        </label>
        <label className="inline-field">
          Địa chỉ{" "}
          <input type="text" autoComplete="off" placeholder={chosen?.default_base_url || "http://…/v1"} value={url} onChange={(event) => setUrl(event.target.value)} />
        </label>
        <Button primary onClick={() => void add()}>
          Thêm
        </Button>
      </Row>
    </>
  );
}
