import type { Kind } from "./Badge";

export interface MessageState {
  text: string;
  kind: Kind;
  version: number;
}

/** A status line. A new ``version`` replays the flash, so a repeated success is visibly a new one. */
export function Message({ message }: { message: MessageState }) {
  return (
    <p key={message.version} className={message.kind ? `message ${message.kind}` : "message"} role="status">
      {message.text}
    </p>
  );
}
