import { Button, Field, TextArea } from "../../components/ui";
import type { Draft } from "./draft";

export function GlossaryForm({ draft, onChange, onSave }: { draft: Draft; onChange: (next: Draft) => void; onSave: () => void }) {
  return (
    <section id="sub-glossary">
      <Field label="Từ không bao giờ dịch (mỗi dòng một từ hoặc cụm từ)">
        <TextArea label="Từ không bao giờ dịch" rows={6} placeholder="Tên riêng, tên chiêu thức…" value={draft.never} onChange={(never) => onChange({ ...draft, never })} />
      </Field>
      <Field
        label={
          <>
            Từ luôn dịch thành một từ cố định (mỗi dòng: <code>English = Tiếng Việt</code>)
          </>
        }
      >
        <TextArea label="Từ điển" rows={6} placeholder="English term = Từ tiếng Việt" value={draft.glossary} onChange={(glossary) => onChange({ ...draft, glossary })} />
      </Field>
      <Button primary onClick={onSave}>
        Lưu
      </Button>
    </section>
  );
}
