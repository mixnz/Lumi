import { useState } from "react";

import { Message } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { usePageEvent } from "../../hooks/usePageEvent";
import { AdvancedForm } from "./AdvancedForm";
import { GlossaryForm } from "./GlossaryForm";
import { useProfileSettings } from "./useProfileSettings";

type Sub = "regions" | "glossary" | "advanced";

/** The "Từ điển" and "Nâng cao" tabs of the profile view; the page says which tab is open ("regions" is not ours). */
export function ProfileSettings() {
  const [sub, setSub] = useState<Sub>("regions");
  const [message, show] = useMessage();
  const { draft, setDraft, languages, engines, save } = useProfileSettings(show);
  usePageEvent<Sub>("sub-changed", setSub);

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
