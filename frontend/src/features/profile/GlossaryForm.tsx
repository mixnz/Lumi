import { Button, Field, TextArea } from "../../components/ui";
import type { Draft } from "./draft";

const NEVER = "Giữ nguyên, không dịch (mỗi dòng một từ hoặc cụm từ)";
const FIXED = "Luôn dịch thành (mỗi dòng: English = Tiếng Việt)";

export function GlossaryForm({ draft, onChange, onSave }: { draft: Draft; onChange: (next: Draft) => void; onSave: () => void }) {
  return (
    <section id="sub-glossary">
      <div className="two-columns">
        <Field label={NEVER}>
          <TextArea label={NEVER} rows={14} placeholder="Tên riêng, tên chiêu thức…" value={draft.never} onChange={(never) => onChange({ ...draft, never })} />
        </Field>
        <Field label={FIXED}>
          <TextArea label={FIXED} rows={14} placeholder="English term = Từ tiếng Việt" value={draft.glossary} onChange={(glossary) => onChange({ ...draft, glossary })} />
        </Field>
      </div>
      <div className="actions">
        <Button variant="primary" onClick={onSave}>
          Lưu từ điển
        </Button>
      </div>
    </section>
  );
}
