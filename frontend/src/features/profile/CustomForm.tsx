import { Select, SettingRow } from "../../components/ui";
import type { Option } from "../../components/ui";
import type { EnginesView, Language } from "../../lib/types";
import type { CustomKey, Draft } from "./draft";
import type { Errors } from "./useProfileSettings";

export function providerOptions(engines: EnginesView | null, current: string): Option[] {
  const options: Option[] = [{ value: "", label: "Theo thiết lập chung" }];
  for (const t of engines?.translators ?? []) {
    if (t.configured || t.name === current) options.push({ value: t.name, label: t.name + (t.configured ? "" : " (chưa cấu hình)") });
  }
  if (current && !options.some((option) => option.value === current)) options.push({ value: current, label: current });
  return options;
}

const NUMBERS: { key: CustomKey; label: string; min: number; max: number; step: number }[] = [
  { key: "context", label: "Số câu trước làm ngữ cảnh", min: 0, max: 10, step: 1 },
  { key: "poll", label: "Quét màn hình mỗi (ms)", min: 100, max: 2000, step: 25 },
  { key: "stable", label: "Chờ chữ đứng yên (ms)", min: 100, max: 3000, step: 25 },
  { key: "fastPoll", label: "Quét nhanh khi có chữ (ms)", min: 50, max: 1000, step: 25 },
];

export function CustomForm({
  draft,
  languages,
  engines,
  errors,
  onChange,
  onCommit,
}: {
  draft: Draft;
  languages: Language[];
  engines: EnginesView | null;
  errors: Errors;
  onChange: (next: Draft) => void;
  onCommit: (key: CustomKey, value: string) => void;
}) {
  const set = (key: CustomKey, value: string) => onChange({ ...draft, [key]: value });
  const choose = (key: CustomKey, value: string) => {
    set(key, value);
    onCommit(key, value);
  };
  const typed = (key: CustomKey) => ({
    value: draft[key],
    onChange: (event: React.ChangeEvent<HTMLInputElement>) => set(key, event.target.value),
    onBlur: (event: React.FocusEvent<HTMLInputElement>) => onCommit(key, event.target.value),
    onKeyDown: (event: React.KeyboardEvent<HTMLInputElement>) => event.key === "Enter" && event.currentTarget.blur(),
  });

  return (
    <section id="sub-custom">
      <div className="card">
        <SettingRow label="Ngôn ngữ trên màn hình">
          <Select
            aria-label="Ngôn ngữ trên màn hình"
            options={languages.map((l) => ({ value: l.code, label: l.title }))}
            value={draft.language}
            onChange={(event) => choose("language", event.target.value)}
          />
        </SettingRow>
        <SettingRow label="Mô hình dịch cho profile này" help="“Theo thiết lập chung” dùng các mô hình đang bật trong Thiết lập → Dịch.">
          <Select
            aria-label="Mô hình dịch cho profile này"
            options={providerOptions(engines, draft.provider)}
            value={draft.provider}
            onChange={(event) => choose("provider", event.target.value)}
          />
        </SettingRow>
        <SettingRow label="Tên model" description="Để trống để dùng model mặc định">
          <input type="text" aria-label="Tên model" placeholder="mặc định" {...typed("model")} />
        </SettingRow>
      </div>
      <details>
        <summary>Tinh chỉnh tốc độ đọc</summary>
        <div className="card">
          {NUMBERS.map((field) => (
            <SettingRow key={field.key} label={field.label} description={errors[field.key] && <span className="field-error" role="alert">{errors[field.key]}</span>}>
              <input type="number" aria-label={field.label} min={field.min} max={field.max} step={field.step} {...typed(field.key)} />
            </SettingRow>
          ))}
        </div>
      </details>
    </section>
  );
}
