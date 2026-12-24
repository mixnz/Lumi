const PATHS = {
  play: "m7 4 13 8-13 8z",
  stop: "M6 6h12v12H6z",
  refresh: "M20 11a8 8 0 1 0-2 6M20 4v7h-7",
  plus: "M12 5v14M5 12h14",
  trash: "M4 7h16M9 7V4h6v3M6 7l1 13h10l1-13",
  copy: "M9 9h11v11H9zM5 15V4h10",
  pen: "M4 20h4L19 9l-4-4L4 16z",
  back: "M19 12H5M11 6l-6 6 6 6",
  list: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
  settings: "M4 6h9M19 6h1M4 12h3M13 12h7M4 18h11M13 6a3 3 0 1 0 6 0 3 3 0 1 0-6 0M7 12a3 3 0 1 0 6 0 3 3 0 1 0-6 0M15 18a3 3 0 1 0 6 0 3 3 0 1 0-6 0",
  chevron: "m6 9 6 6 6-6",
  close: "M6 6l12 12M18 6 6 18",
} as const;

export type IconName = keyof typeof PATHS;

/** A decorative line icon; the control it sits in carries the name. */
export function Icon({ name }: { name: IconName }) {
  return (
    <svg className="icon" viewBox="0 0 24 24" aria-hidden="true">
      <path d={PATHS[name]} />
    </svg>
  );
}
