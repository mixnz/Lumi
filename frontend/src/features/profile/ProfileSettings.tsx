import { Message } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { usePageState } from "../../hooks/usePageState";
import { AdvancedForm } from "./AdvancedForm";
import { GlossaryForm } from "./GlossaryForm";
import { useProfileSettings } from "./useProfileSettings";

/** The "Từ điển" and "Nâng cao" tabs of the profile view; the page says which tab is open ("regions" is not ours). */
export function ProfileSettings() {
  const sub = usePageState("sub", "sub-changed");
  const [message, show] = useMessage();
  const { draft, setDraft, languages, engines, save } = useProfileSettings(show);

  if (!draft || sub === "regions") return null;
  return (
    <>
      {sub === "glossary" ? (
        <GlossaryForm draft={draft} onChange={setDraft} onSave={() => void save()} />
      ) : (
        <AdvancedForm draft={draft} languages={languages} engines={engines} onChange={setDraft} onSave={() => void save()} />
      )}
      <Message message={message} />
    </>
  );
}
