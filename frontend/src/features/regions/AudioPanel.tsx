import { useEffect } from "react";

import { Message, Select, SettingRow, Switch } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { useServerState } from "../../lib/serverState";
import type { Recognizer } from "./types";
import { ComponentRow } from "../components/ComponentRow";
import { useComponents } from "../components/useComponents";
import { capture } from "./captureController";
import { ListenServerCard } from "./ListenServerCard";
import { useCapture } from "./useCapture";

const RECOGNIZERS: { value: Recognizer; label: string }[] = [
  { value: "parakeet", label: "Parakeet" },
  { value: "whisper-base", label: "faster-whisper base.en" },
  { value: "whisper-small", label: "faster-whisper small.en" },
  { value: "whisper-remote", label: "faster-whisper trên máy khác (GPU)" },
];

/** What a profile that reads sound shows instead of the picture and its regions. */
export function AudioPanel() {
  const { skipBacklog, captionsOnly, recognizer } = useCapture();
  const [message, show] = useMessage();
  const { items, install, remove, reload } = useComponents(show);
  // the whisper component brings the listening one with it, so one button is enough
  const needed = recognizer === "whisper-base" || recognizer === "whisper-small" ? ["listen-whisper", "listen"] : ["listen"];
  const component = needed.map((id) => items?.find((item) => item.id === id)).find((item) => item && item.state !== "ready");

  // installed or removed somewhere else (the settings tab)
  const states = useServerState((state) => JSON.stringify(state?.components));
  useEffect(() => {
    void reload();
  }, [states, reload]);

  return (
    <div className="page">
      <div className="column">
        <p className="muted">
          Lumi nghe tiếng Anh từ cửa sổ đã chọn (mọi tab của một trình duyệt là một nguồn), rồi dịch và đọc tiếng Việt. Giọng của Lumi và
          chương trình khác không bị nghe.
        </p>
        <div className="card">
          {component && (
            <ComponentRow item={component} onInstall={() => void install(component)} onRemove={() => void remove(component)} />
          )}
          <SettingRow
            label="Cách nhận giọng nói"
            description="Đổi được cả khi đang nghe. Parakeet: nhanh nhất. base.en: chậm hơn, hay sai chữ hơn. small.en: đúng chữ hơn base.en nhưng chữ ra trễ khoảng 3 giây. Máy khác: cần một máy có card NVIDIA chạy dịch vụ nhận giọng nói."
          >
            <Select
              aria-label="Cách nhận giọng nói"
              options={RECOGNIZERS}
              value={recognizer}
              onChange={(event) => void capture.setRecognizer(event.target.value as Recognizer)}
            />
          </SettingRow>
          <SettingRow
            label="Chỉ hiện chữ tiếng Anh"
            description="Hiện chữ ngay khi nghe được, không dịch, không đọc: để xem nghe nhanh và đúng đến đâu. Bật phụ đề đè trong Thiết lập để thấy ngay trên video."
          >
            <Switch label="Chỉ hiện chữ tiếng Anh" checked={captionsOnly} onChange={(checked) => void capture.setCaptionsOnly(checked)} />
          </SettingRow>
          <SettingRow label="Bỏ câu cũ khi tụt quá xa" description="Hơn 3 câu đang chờ đọc thì câu cũ chỉ hiện phụ đề, không đọc. Hợp với video.">
            <Switch label="Bỏ câu cũ khi tụt quá xa" checked={skipBacklog} onChange={(checked) => void capture.setSkipBacklog(checked)} />
          </SettingRow>
        </div>
        {recognizer === "whisper-remote" && <ListenServerCard />}
        <Message message={message} />
      </div>
    </div>
  );
}
