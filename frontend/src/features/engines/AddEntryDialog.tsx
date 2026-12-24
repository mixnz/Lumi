import { useState } from "react";
import type { ReactNode } from "react";

import { Button, Dialog, Field, Select, TextInput } from "../../components/ui";
import type { TranslatorInfo } from "../../lib/types";

/** Add an API key or a server address as a new translator row; ``children`` shows what went wrong. */
export function AddEntryDialog({
  translators,
  onAdd,
  onClose,
  children,
}: {
  translators: TranslatorInfo[];
  onAdd: (body: object) => Promise<boolean>;
  onClose: () => void;
  children: ReactNode;
}) {
  const [provider, setProvider] = useState("");
  const [label, setLabel] = useState("");
  const [key, setKey] = useState("");
  const [model, setModel] = useState("");
  const [url, setUrl] = useState("");

  const chosen = translators.find((t) => t.name === provider) ?? translators[0];
  const options = translators.map((t) => ({ value: t.name, label: t.name + (t.local ? " (máy chủ)" : "") }));

  const add = async () => {
    if (await onAdd({ provider: chosen?.name ?? "", label, api_key: key.trim(), model, base_url: url })) onClose();
  };

  return (
    <Dialog title="Thêm mô hình dịch" onClose={onClose}>
      <Field label="Nhà cung cấp">
        <Select aria-label="Nhà cung cấp" options={options} value={chosen?.name ?? ""} onChange={(event) => setProvider(event.target.value)} />
      </Field>
      <Field label="Tên gọi">
        <TextInput label="Tên gọi" placeholder="ví dụ Gemini 2" value={label} onChange={(event) => setLabel(event.target.value)} />
      </Field>
      <Field label="Khóa API">
        <input
          type="password"
          autoComplete="off"
          aria-label="Khóa API"
          disabled={!!chosen?.local}
          placeholder={chosen?.local ? "không cần khóa" : "dán khóa API"}
          value={key}
          onChange={(event) => setKey(event.target.value)}
        />
      </Field>
      <details>
        <summary>Model và địa chỉ (không bắt buộc)</summary>
        <Field label="Model">
          <TextInput label="Model" placeholder={chosen?.default_model ? "mặc định: " + chosen.default_model : "tên model"} value={model} onChange={(event) => setModel(event.target.value)} />
        </Field>
        <Field label="Địa chỉ">
          <TextInput label="Địa chỉ" placeholder={chosen?.default_base_url || "http://…/v1"} value={url} onChange={(event) => setUrl(event.target.value)} />
        </Field>
      </details>
      {children}
      <div className="dialog-actions">
        <Button variant="ghost" onClick={onClose}>
          Hủy
        </Button>
        <Button variant="primary" onClick={() => void add()}>
          Thêm
        </Button>
      </div>
    </Dialog>
  );
}
