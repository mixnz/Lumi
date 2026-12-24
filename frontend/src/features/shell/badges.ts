export interface SpeechStatus {
  state: string;
  waiting?: number;
  speed?: number;
}

/** What the dock says while the voice speaks; "" when it is quiet. */
export function speechText(status: SpeechStatus): string {
  if (status.state !== "speaking") return "";
  return `Đang phát giọng · còn ${status.waiting ?? 0} câu chờ · ×${(status.speed ?? 1).toFixed(1)}`;
}
