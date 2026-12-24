import { useState } from "react";

import { Button, Card, Message } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { AddEntryDialog } from "./AddEntryDialog";
import { EngineRow } from "./EngineRow";
import { useEngines } from "./useEngines";

function summary(enabled: number): string {
  if (enabled > 1) return `${enabled} mô hình đang dịch, dùng luân phiên.`;
  return enabled === 1 ? "1 mô hình đang dịch." : "Chưa bật mô hình nào: các câu sẽ không được dịch.";
}

const HELP =
  "Mỗi dòng là một khóa API (hoặc máy chủ) hay một mô hình chạy trên máy này. Bật nhiều dòng thì các câu lần lượt dùng từng dòng; dòng bị lỗi tạm bị bỏ qua 30 giây. Lưu khóa không tự bật dịch. Khóa được lưu trong thư mục data của app, không gửi đi đâu khác. Cache: nhớ bản dịch của dòng đó. Mô hình chạy trên máy này cần tải ở “Tải thêm”.";

export function EnginesCard() {
  const [message, show] = useMessage();
  const engines = useEngines(show);
  const [adding, setAdding] = useState(false);
  const entries = engines.view?.entries ?? [];

  return (
    <Card
      id="engines"
      title="Mô hình dịch"
      help={HELP}
      action={
        <Button icon="plus" disabled={!engines.view} onClick={() => setAdding(true)}>
          Thêm mô hình
        </Button>
      }
    >
      {entries.map((entry) => (
        <EngineRow key={entry.id} entry={entry} info={engines.view?.translators.find((t) => t.name === entry.provider)} actions={engines} />
      ))}
      {engines.view && <p className="setting-row muted">{summary(entries.filter((entry) => entry.enabled).length)}</p>}
      {adding ? (
        <AddEntryDialog translators={engines.view?.translators ?? []} onAdd={engines.add} onClose={() => setAdding(false)}>
          <Message message={message} />
        </AddEntryDialog>
      ) : (
        <Message message={message} />
      )}
    </Card>
  );
}
