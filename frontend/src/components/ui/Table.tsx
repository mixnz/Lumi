import type { ReactNode } from "react";

/** A table in the page's own style; rows go in as children. */
export function Table({ headers, children }: { headers: string[]; children: ReactNode }) {
  return (
    <table className="regions">
      <thead>
        <tr>
          {headers.map((header, index) => (
            <th key={index}>{header}</th>
          ))}
        </tr>
      </thead>
      <tbody>{children}</tbody>
    </table>
  );
}
