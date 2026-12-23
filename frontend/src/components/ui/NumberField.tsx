/** A labelled number box. The value stays text while typing; the caller checks it when saving. */
export function NumberField({
  label,
  value,
  min,
  max,
  step,
  title,
  onChange,
  onCommit,
}: {
  label: string;
  value: string;
  min: number;
  max: number;
  step: number;
  title?: string;
  onChange: (value: string) => void;
  onCommit?: () => void;
}) {
  return (
    <label title={title}>
      {label}{" "}
      <input
        type="number"
        min={min}
        max={max}
        step={step}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onBlur={onCommit}
      />
    </label>
  );
}
