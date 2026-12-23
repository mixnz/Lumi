import { useCallback, useEffect, useRef, useState } from "react";

import type { Kind, MessageState } from "../components/ui";

const OK_VISIBLE_MS = 3500;

/** A status line: a success clears itself after a few seconds, an error stays until something replaces it. */
export function useMessage(): [MessageState, (text: string, kind?: Kind) => void] {
  const [message, setMessage] = useState<MessageState>({ text: "", kind: "", version: 0 });
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);

  const show = useCallback((text: string, kind: Kind = "") => {
    clearTimeout(timer.current);
    setMessage((previous) => ({ text, kind, version: previous.version + 1 }));
    if (text && kind === "ok") timer.current = setTimeout(() => setMessage((previous) => ({ text: "", kind: "", version: previous.version + 1 })), OK_VISIBLE_MS);
  }, []);

  useEffect(() => () => clearTimeout(timer.current), []);
  return [message, show];
}
