import { useSyncExternalStore } from "react";

import { pageState, subscribePageState } from "../lib/pageState";
import type { PageState } from "../lib/pageState";

/** One value of ``pageState``, current at mount and after every change. */
export function usePageState<K extends keyof PageState>(key: K): PageState[K] {
  return useSyncExternalStore(subscribePageState, () => pageState()[key]);
}
