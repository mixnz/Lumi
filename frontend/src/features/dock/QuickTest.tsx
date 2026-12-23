import { useState } from "react";

import { Button, Message } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { api, errorMessage } from "../../lib/api";

/** Paste an English sentence to translate and speak it without reading the screen. */
export function QuickTest() {
  const [text, setText] = useState("");
  const [message, show] = useMessage();

  const send = async () => {
    const trimmed = text.trim();
    if (!trimmed) return;
    show("");
    try {
      await api("/api/text", { method: "POST", body: { text: trimmed } });
      setText("");
    } catch (error) {
      show(errorMessage(error, "Gửi lỗi."));
    }
  };

  return (
    <>
      <h3>Thử nhanh</h3>
      <textarea
        id="text"
        rows={2}
        aria-label="Câu cần thử"
        placeholder="Dán một câu tiếng Anh để thử dịch và đọc…"
        value={text}
        onChange={(event) => setText(event.target.value)}
        onKeyDown={(event) => (event.ctrlKey || event.metaKey) && event.key === "Enter" && void send()}
      />
      <Button onClick={() => void send()}>Dịch và đọc</Button>
      <Message message={message} />
    </>
  );
}
