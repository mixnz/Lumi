import { useCallback, useEffect, useState } from "react";

import { Button, Card, Message, Row } from "../../components/ui";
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
    try {
      await api("/api/cache", { method: "DELETE" });
      await load();
      show("Đã xóa.", "ok");
    } catch (error) {
      show(errorMessage(error, "Không xóa được."));
    }
  };

  return (
    <Card
      id="cache"
      title="Bộ nhớ đệm bản dịch"
      hint="Câu đã dịch được nhớ lại, câu lặp lại dùng ngay bản dịch cũ, nhanh và đỡ tốn API. Dòng nào được nhớ do ô “Cache” của dòng đó trong bảng mô hình dịch. Bản dịch nhớ không phụ thuộc các câu đứng trước nó."
    >
      <Row>
        {entries !== null && <span className="hint-line">{entries} câu đang được nhớ</span>}
        <Button onClick={() => void clear()}>Xóa bộ nhớ đệm</Button>
        <Message message={message} />
      </Row>
    </Card>
  );
}
