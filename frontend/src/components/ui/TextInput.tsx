import type { InputHTMLAttributes } from "react";

export function TextInput({ label, ...props }: { label: string } & Omit<InputHTMLAttributes<HTMLInputElement>, "type" | "aria-label">) {
  return <input type="text" autoComplete="off" aria-label={label} {...props} />;
}
