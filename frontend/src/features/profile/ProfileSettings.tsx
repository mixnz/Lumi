import { Message } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { usePageState } from "../../hooks/usePageState";
import { CustomForm } from "./CustomForm";
import { GlossaryForm } from "./GlossaryForm";
import { useProfileSettings } from "./useProfileSettings";

/** The "Từ điển" and "Tùy chỉnh" tabs of the profile view; the page says which tab is open ("regions" is not ours). */
export function ProfileSettings() {
  const sub = usePageState("sub");
  const [message, show] = useMessage();
  const { draft, setDraft, languages, engines, errors, saveGlossary, commit } = useProfileSettings(show);

  if (!draft || sub === "regions") return null;
  return (
    <div className="page">
      <div className="column">
        {sub === "glossary" ? (
          <GlossaryForm draft={draft} onChange={setDraft} onSave={saveGlossary} />
        ) : (
          <CustomForm draft={draft} languages={languages} engines={engines} errors={errors} onChange={setDraft} onCommit={commit} />
        )}
        <Message message={message} />
      </div>
    </div>
  );
}
