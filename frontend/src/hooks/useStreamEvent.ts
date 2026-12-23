import { useEffect, useRef } from "react";

import { eventStream } from "../lib/events";

/** Runs ``handler`` for every server event of ``type``, and ``onReconnect`` when the server came back. */
export function useStreamEvent<T>(type: string, handler: (event: T) => void, onReconnect?: () => void): void {
  const latest = useRef({ handler, onReconnect });
  latest.current = { handler, onReconnect };

  useEffect(() => {
    const stream = eventStream();
    const stopEvents = stream.on(type, (event) => latest.current.handler(event));
    const stopReconnects = stream.onReconnect(() => latest.current.onReconnect?.());
    return () => {
      stopEvents();
      stopReconnects();
    };
  }, [type]);
}
