import { Card, Message, Table } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { ComponentRow } from "./ComponentRow";
import { useComponents } from "./useComponents";

export function ComponentsCard() {
  const [message, show] = useMessage();
  const { items, install, remove } = useComponents(show);
  if (!items?.length) return null; // nothing to offer on this build

  return (
    <Card
      id="components"
      title="Thành phần tải thêm"
      hint="Các phần nặng không đi kèm bản cài; bấm tải khi cần. Chúng được lưu trong thư mục components của app và được kiểm tra mã băm trước khi dùng."
    >
      <Table headers={["Thành phần", "Dung lượng", "Trạng thái", ""]}>
        {items.map((item) => (
          <ComponentRow key={item.id} item={item} onInstall={() => void install(item)} onRemove={() => void remove(item)} />
        ))}
      </Table>
      <Message message={message} />
    </Card>
  );
}
