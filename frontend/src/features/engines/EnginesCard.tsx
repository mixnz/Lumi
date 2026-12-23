import { Card, HintLine, Message, Table } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { AddEntryForm } from "./AddEntryForm";
import { CloudRow } from "./CloudRow";
import { LocalRow } from "./LocalRow";
import { useEngines } from "./useEngines";

export function summary(enabled: number): string {
  if (enabled > 1) return `${enabled} dòng đang dịch: các câu lần lượt dùng từng dòng, hết vòng thì quay lại từ đầu.`;
  if (enabled === 1) return "1 dòng đang dịch.";
  return "Chưa tick dòng nào để dịch: các câu sẽ báo thiếu engine dịch.";
}

export function EnginesCard() {
  const [message, show] = useMessage();
  const { view, patch, remove, add, test, toggleLocal } = useEngines(show);
  const entries = view?.entries ?? [];

  return (
    <Card
      id="engines"
      title="Mô hình dịch"
      hint="Mỗi dòng là một khóa API (hoặc máy chủ) hay một mô hình chạy trên máy này. Dịch: dòng đó tham gia dịch. Tick nhiều dòng thì các câu lần lượt dùng từng dòng, hết vòng thì quay lại từ đầu; dòng bị lỗi tạm bị bỏ qua 30 giây. Cache: nhớ bản dịch của dòng đó. Lưu khóa không tự bật dịch. Khóa được lưu trong thư mục data của app, không gửi đi đâu khác. Mô hình chạy trên máy này cần tải ở mục “Thành phần tải thêm”, dùng GPU nên tốn thêm VRAM của game; có thể bật song song nhiều mô hình."
    >
      {entries.length > 0 && (
        <Table headers={["Dịch", "Cache", "Tên", "Nhà cung cấp", "Model", "Khóa API", "Địa chỉ", ""]}>
          {entries.map((entry) =>
            entry.kind === "local" ? (
              <LocalRow key={entry.id} entry={entry} onPatch={(body, done) => patch(entry, body, done)} onTest={() => void test(entry)} onToggle={() => void toggleLocal(entry)} />
            ) : (
              <CloudRow
                key={entry.id}
                entry={entry}
                info={view?.translators.find((t) => t.name === entry.provider)}
                onPatch={(body, done) => patch(entry, body, done)}
                onTest={() => void test(entry)}
                onRemove={() => void remove(entry)}
              />
            ),
          )}
        </Table>
      )}
      {view && <HintLine>{summary(entries.filter((entry) => entry.enabled).length)}</HintLine>}
      <AddEntryForm translators={view?.translators ?? []} onAdd={add} />
      <Message message={message} />
    </Card>
  );
}
