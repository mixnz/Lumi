/** A tick in the translators table ("translate" or "cache") for one row. */
export function EntryTick({ title, label, checked, onChange }: { title: string; label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <td>
      <input type="checkbox" title={title} aria-label={`${title}: ${label}`} checked={checked} onChange={(event) => onChange(event.target.checked)} />
    </td>
  );
}
