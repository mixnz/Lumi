import type { ButtonHTMLAttributes } from "react";

import { Icon } from "./Icon";
import type { IconName } from "./Icon";

export type Variant = "primary" | "secondary" | "ghost" | "danger";

export function Button({
  variant = "secondary",
  icon,
  className = "",
  children,
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; icon?: IconName }) {
  const classes = ["btn", variant === "secondary" ? "" : variant, icon && !children ? "square" : "", className].filter(Boolean).join(" ");
  return (
    <button type="button" className={classes} {...props}>
      {icon && <Icon name={icon} />}
      {children}
    </button>
  );
}
