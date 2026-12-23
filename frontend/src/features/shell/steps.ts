export interface StartStep {
  done: boolean;
  text: string;
  /** What the button of an undone step does; none when the step has no button. */
  action?: "open-settings" | "open-regions";
  actionText?: string;
}

export interface StartInput {
  voiceReady: boolean;
  speechInstalled: boolean;
  translators: number;
  regions: number;
  settingsOpen: boolean;
}

/** The "Cần làm trước khi dùng" list: what is still missing before Start can read and speak. */
export function buildSteps(input: StartInput): StartStep[] {
  return [
    {
      done: input.voiceReady,
      text: input.speechInstalled ? "Nạp giọng đọc." : "Tải thành phần giọng đọc, rồi nạp giọng.",
      action: "open-settings",
      actionText: "Mở Thiết lập",
    },
    {
      done: input.translators > 0,
      text: "Tick “Dịch” cho ít nhất một mô hình (khóa API hoặc mô hình trên máy này).",
      action: "open-settings",
      actionText: "Mở Thiết lập",
    },
    {
      done: input.regions > 0,
      text: "Chọn nguồn, kéo chuột trên ảnh để vẽ vùng chứa chữ.",
      ...(input.settingsOpen ? { action: "open-regions" as const, actionText: "Mở profile" } : {}),
    },
  ];
}
