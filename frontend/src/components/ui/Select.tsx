import type { SelectHTMLAttributes } from "react";

export interface Option {
  value: string;
  label: string;
}

export function Select({ options, ...props }: { options: Option[] } & SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select {...props}>
      {options.map((option) => (
        <option key={option.value} value={option.value}>
          {option.label}
        </option>
      ))}
    </select>
  );
}
