import { useState } from "react";

import type { PageEvent } from "../lib/appEvents";
import { pageState } from "../lib/pageState";
import type { PageState } from "../lib/pageState";
import { usePageEvent } from "./usePageEvent";

/** A value the plain page keeps in ``pageState``, current at mount and after each of its events. */
export function usePageState<K extends keyof PageState>(key: K, event: PageEvent): PageState[K] {
  const [value, setValue] = useState(() => pageState()[key]);
  usePageEvent(event, () => setValue(pageState()[key]));
  return value;
}
