import type { TextareaHTMLAttributes } from "react";

/** A text area that reports its text, not the event. */
export function TextArea({
  label,
  onChange,
  ...props
}: { label: string; onChange: (value: string) => void } & Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "onChange" | "aria-label">) {
  return <textarea aria-label={label} onChange={(event) => onChange(event.target.value)} {...props} />;
}
