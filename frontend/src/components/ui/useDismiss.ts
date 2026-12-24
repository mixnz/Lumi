import { useEffect, useRef } from "react";

/** Calls ``close`` on Escape and, unless ``outside`` is false, on a press outside the returned element. */
export function useDismiss<T extends HTMLElement>(open: boolean, close: () => void, outside = true) {
  const element = useRef<T>(null);
  const latest = useRef(close);
  latest.current = close;

  useEffect(() => {
    if (!open) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") latest.current();
    };
    const onPress = (event: Event) => {
      if (outside && !element.current?.contains(event.target as Node)) latest.current();
    };
    document.addEventListener("keydown", onKey);
    document.addEventListener("pointerdown", onPress);
    return () => {
      document.removeEventListener("keydown", onKey);
      document.removeEventListener("pointerdown", onPress);
    };
  }, [open, outside]);
  return element;
}
