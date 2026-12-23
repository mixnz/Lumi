import { useEffect, useState } from "react";

import { Card, Checkbox, Message, Row, Slider } from "../../components/ui";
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

  return (
    <Card
      id="ducking"
      title="Giảm âm lượng máy khi đọc"
      hint="Khi Lumi đọc, âm lượng các ứng dụng khác giảm xuống rồi tăng lại từ từ khi đọc xong."
    >
      <Row>
        <Checkbox label="Bật" checked={config.enabled} onChange={(enabled) => void save({ ...config, enabled })} />
        <Slider
          label="Các app khác còn"
          unit="%"
          min={0}
          max={100}
          step={5}
          value={config.level}
          disabled={!config.enabled}
          onChange={(level) => setConfig({ ...config, level })}
          onCommit={(level) => void save({ ...config, level })}
        />
        <Message message={message} />
      </Row>
    </Card>
  );
}
