import { useEffect, useRef } from "react";

import type { PageEvent } from "../lib/appEvents";

/** Runs ``handler`` each time the plain page sends ``lumi:<name>``. */
export function usePageEvent<T = undefined>(name: PageEvent, handler: (detail: T) => void): void {
  const latest = useRef(handler);
  latest.current = handler;
  useEffect(() => {
    const listener = (event: Event) => latest.current((event as CustomEvent<T>).detail);
    window.addEventListener("lumi:" + name, listener);
    return () => window.removeEventListener("lumi:" + name, listener);
  }, [name]);
}
