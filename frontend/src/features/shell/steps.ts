export type StepAction = "open-voice" | "open-extra" | "open-translate" | "open-regions";

export interface StartStep {
  done: boolean;
  text: string;
  /** Where to go to do it. */
  action: StepAction;
}

export interface StartInput {
  voiceReady: boolean;
  speechInstalled: boolean;
  translators: number;
  regions: number;
  /** What the profile reads; sound needs its recognizer instead of a region. */
  input?: "screen" | "audio";
  listenInstalled?: boolean;
}

/** What is still missing before Start can read and speak. */
export function buildSteps(input: StartInput): StartStep[] {
  return [
    {
      done: input.voiceReady,
      text: input.speechInstalled ? "Nạp giọng đọc" : "Tải thành phần giọng đọc",
      action: input.speechInstalled ? "open-voice" : "open-extra",
    },
    { done: input.translators > 0, text: "Chọn mô hình dịch", action: "open-translate" },
    input.input === "audio"
      ? { done: !!input.listenInstalled, text: "Tải thành phần nhận giọng nói", action: "open-regions" }
      : { done: input.regions > 0, text: "Vẽ vùng chứa chữ", action: "open-regions" },
  ];
}
