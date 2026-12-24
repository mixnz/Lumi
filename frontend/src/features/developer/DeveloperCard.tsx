import { useEffect, useState } from "react";

import { Card, Message, SettingRow, Switch } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { api, errorMessage } from "../../lib/api";

export function DeveloperCard() {
  const [enabled, setEnabled] = useState<boolean | null>(null);
  const [message, show] = useMessage();

  useEffect(() => {
    api<{ enabled: boolean }>("/api/developer").then((data) => setEnabled(data.enabled), () => undefined);
  }, []);

  const save = async (next: boolean) => {
    setEnabled(next);
    try {
      await api("/api/developer", { method: "PUT", body: { enabled: next } });
      show("Đã lưu.", "ok");
    } catch (error) {
      setEnabled(!next);
      show(errorMessage(error, "Không lưu được."));
    }
  };

  const label = "Developer mode";
  return (
    <Card id="developer-settings">
      <SettingRow
        label={label}
        help="Ghi mọi lần đọc chữ vào file data/ocr_reads.log. Phụ đề đè lên game hiện cả tiếng Anh, tiếng Việt, độ tự tin và điểm từ điển."
      >
        <Switch label={label} checked={!!enabled} disabled={enabled === null} onChange={(next) => void save(next)} />
      </SettingRow>
      <Message message={message} />
    </Card>
  );
}
