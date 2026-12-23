import type { ButtonHTMLAttributes } from "react";

export function Button({ primary = false, className = "", ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { primary?: boolean }) {
  return <button type="button" className={[primary ? "primary" : "", className].filter(Boolean).join(" ") || undefined} {...props} />;
}
