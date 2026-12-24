import { Card, Message } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { ComponentRow } from "./ComponentRow";
import { useComponents } from "./useComponents";

export function ComponentsCard() {
  const [message, show] = useMessage();
  const { items, install, remove } = useComponents(show);
  if (!items?.length) return null; // nothing to offer on this build

  return (
    <Card id="components" title="Thành phần tải thêm" help="Các phần nặng không đi kèm bản cài. Chúng được lưu trong thư mục components của app và được kiểm tra mã băm trước khi dùng.">
      {items.map((item) => (
        <ComponentRow key={item.id} item={item} onInstall={() => void install(item)} onRemove={() => void remove(item)} />
      ))}
      <Message message={message} />
    </Card>
  );
}
