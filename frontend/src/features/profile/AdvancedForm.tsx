import { Button, Field, Row, Select } from "../../components/ui";
import type { Option } from "../../components/ui";
import type { EnginesView, Language } from "../../lib/types";
import { createProfile, deleteProfile } from "../page/pageController";
import type { Draft } from "./draft";

export function providerOptions(engines: EnginesView | null, current: string): Option[] {
  const options: Option[] = [{ value: "", label: "(mặc định của app)" }];
  for (const t of engines?.translators ?? []) {
    if (t.configured || t.name === current) options.push({ value: t.name, label: t.name + (t.configured ? "" : " (chưa cấu hình)") });
  }
  if (current && !options.some((option) => option.value === current)) options.push({ value: current, label: current });
  return options;
}

function NumberInput({ label, min, max, step, value, onChange }: { label: string; min: number; max: number; step: number; value: string; onChange: (v: string) => void }) {
  return (
    <Field label={label}>
      <input type="number" min={min} max={max} step={step} value={value} onChange={(event) => onChange(event.target.value)} />
    </Field>
  );
}

export function AdvancedForm({
  draft,
  languages,
  engines,
  onChange,
  onSave,
}: {
  draft: Draft;
  languages: Language[];
  engines: EnginesView | null;
  onChange: (next: Draft) => void;
  onSave: () => void;
}) {
  const set = (key: keyof Draft) => (value: string) => onChange({ ...draft, [key]: value });
  return (
    <section id="sub-advanced">
      <Field label="Tên profile">
        <input type="text" maxLength={40} value={draft.name} onChange={(event) => set("name")(event.target.value)} />
      </Field>
      <Row>
        <Field label="Nhà cung cấp dịch">
          <Select options={providerOptions(engines, draft.provider)} value={draft.provider} onChange={(event) => set("provider")(event.target.value)} />
        </Field>
        <Field label="Model">
          <input type="text" placeholder="trống = mặc định" value={draft.model} onChange={(event) => set("model")(event.target.value)} />
        </Field>
      </Row>
      <Row>
        <Field label="Ngôn ngữ trên màn hình">
          <Select options={languages.map((l) => ({ value: l.code, label: l.title }))} value={draft.language} onChange={(event) => set("language")(event.target.value)} />
        </Field>
        <NumberInput label="Ngữ cảnh (số câu trước)" min={0} max={10} step={1} value={draft.context} onChange={set("context")} />
        <NumberInput label="Quét mỗi (ms)" min={100} max={2000} step={25} value={draft.poll} onChange={set("poll")} />
        <NumberInput label="Chờ ổn định (ms)" min={100} max={3000} step={25} value={draft.stable} onChange={set("stable")} />
        <NumberInput label="Quét nhanh khi có chữ (ms)" min={50} max={1000} step={25} value={draft.fastPoll} onChange={set("fastPoll")} />
      </Row>
      <Row>
        <Button primary onClick={onSave}>
          Lưu
        </Button>
        <Button title="Nhân bản profile đang chọn" onClick={() => void createProfile(true)}>
          Nhân bản
        </Button>
        <Button title="Xóa profile đang chọn" onClick={() => void deleteProfile()}>
          Xóa profile
        </Button>
      </Row>
    </section>
  );
}
