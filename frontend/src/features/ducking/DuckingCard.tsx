import { useEffect, useState } from "react";

import { Card, Message, SettingRow, Slider, Switch } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { api, errorMessage } from "../../lib/api";
import type { DuckingConfig } from "../../lib/types";

export function DuckingCard() {
  const [config, setConfig] = useState<DuckingConfig>({ enabled: false, level: 25 });
  const [message, show] = useMessage();

  useEffect(() => {
    api<DuckingConfig>("/api/ducking").then(setConfig, () => undefined);
  }, []);

  const save = async (next: DuckingConfig) => {
    setConfig(next);
    try {
      await api("/api/ducking", { method: "PUT", body: next });
      show("Đã lưu.", "ok");
    } catch (error) {
      show(errorMessage(error, "Không lưu được."));
    }
  };

  const label = "Giảm âm lượng ứng dụng khác khi đọc";
  return (
    <Card id="ducking">
      <SettingRow label={label} help="Khi Lumi đọc, âm lượng các ứng dụng khác giảm xuống rồi tăng lại từ từ khi đọc xong.">
        <Switch label={label} checked={config.enabled} onChange={(enabled) => void save({ ...config, enabled })} />
      </SettingRow>
      {config.enabled && (
        <SettingRow label="Các ứng dụng khác còn">
          <Slider
            label="Các ứng dụng khác còn"
            unit="%"
            min={0}
            max={100}
            step={5}
            value={config.level}
            onChange={(level) => setConfig({ ...config, level })}
            onCommit={(level) => void save({ ...config, level })}
          />
        </SettingRow>
      )}
      <Message message={message} />
    </Card>
  );
}
