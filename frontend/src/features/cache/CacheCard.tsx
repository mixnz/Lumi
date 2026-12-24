import { useCallback, useEffect, useState } from "react";

import { Button, Card, Message, SettingRow } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { api, errorMessage } from "../../lib/api";

export function CacheCard() {
  const [entries, setEntries] = useState<number | null>(null);
  const [message, show] = useMessage();

  const load = useCallback(() => api<{ entries: number }>("/api/cache").then((data) => setEntries(data.entries), () => undefined), []);
  useEffect(() => {
    void load();
  }, [load]);

  const clear = async () => {
    if (!window.confirm("Xóa mọi bản dịch đã nhớ?")) return;
    try {
      await api("/api/cache", { method: "DELETE" });
      await load();
      show("Đã xóa.", "ok");
    } catch (error) {
      show(errorMessage(error, "Không xóa được."));
    }
  };

  return (
    <Card id="cache">
      <SettingRow
        label="Nhớ câu đã dịch"
        description={entries !== null && `${entries} câu đang được nhớ`}
        help="Câu lặp lại dùng ngay bản dịch cũ, nhanh và đỡ tốn API. Bật hay tắt bằng công tắc “Cache” của từng mô hình. Bản dịch nhớ không phụ thuộc các câu đứng trước nó."
      >
        <Button variant="danger" onClick={() => void clear()}>
          Xóa bộ nhớ…
        </Button>
      </SettingRow>
      <Message message={message} />
    </Card>
  );
}
