import { useSyncExternalStore } from "react";

import { capture } from "./captureController";
import type { CaptureState } from "./captureController";

/** The shared capture state (sources, picture, regions, messages). */
export function useCapture(): CaptureState {
  return useSyncExternalStore(capture.subscribe, capture.getState);
}
