import { useEffect } from "react";

import { Message, SettingRow, Switch } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { useServerState } from "../../lib/serverState";
import { ComponentRow } from "../components/ComponentRow";
import { useComponents } from "../components/useComponents";
import { capture } from "./captureController";
import { useCapture } from "./useCapture";

/** What a profile that reads sound shows instead of the picture and its regions. */
export function AudioPanel() {
  const { skipBacklog } = useCapture();
  const [message, show] = useMessage();
  const { items, install, remove, reload } = useComponents(show);
  const component = items?.find((item) => item.id === "listen");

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
          {component && component.state !== "ready" && (
            <ComponentRow item={component} onInstall={() => void install(component)} onRemove={() => void remove(component)} />
          )}
          <SettingRow label="Bỏ câu cũ khi tụt quá xa" description="Hơn 3 câu đang chờ đọc thì câu cũ chỉ hiện phụ đề, không đọc. Hợp với video.">
            <Switch label="Bỏ câu cũ khi tụt quá xa" checked={skipBacklog} onChange={(checked) => void capture.setSkipBacklog(checked)} />
          </SettingRow>
        </div>
        <Message message={message} />
      </div>
    </div>
  );
}
