import { useRef, useState } from "react";

import { Button, Field, TextInput } from "../../components/ui";
import type { FoundServer } from "../../lib/types";
import { FoundServers } from "./FoundServers";

/** Find a server (or type its address), type the code shown on it, pair. */
export function PairForm({
  found,
  busy,
  onFind,
  onPair,
}: {
  found: FoundServer[];
  busy: "find" | "pair" | null;
  onFind: () => void;
  onPair: (address: string, code: string) => Promise<boolean>;
}) {
  const [address, setAddress] = useState("");
  const [code, setCode] = useState("");
  const codeInput = useRef<HTMLInputElement>(null);

  const submit = async () => {
    if (await onPair(address, code)) setCode("");
  };

  return (
    <>
      <div className="found-servers">
        <Button icon="refresh" onClick={onFind} disabled={busy === "find"}>
          Tìm máy chủ
        </Button>
        <FoundServers
          servers={found}
          onPick={(server) => {
            setAddress(server.address);
            codeInput.current?.focus();
          }}
        />
      </div>
      <Field label="Địa chỉ máy chủ">
        <TextInput label="Địa chỉ máy chủ" placeholder="ví dụ 192.168.1.20:8765" value={address} onChange={(event) => setAddress(event.target.value)} />
      </Field>
      <Field label="Mã ghép cặp">
        <input
          ref={codeInput}
          type="text"
          autoComplete="off"
          aria-label="Mã ghép cặp"
          placeholder="mã 6 số"
          inputMode="numeric"
          maxLength={6}
          value={code}
          onChange={(event) => setCode(event.target.value)}
          onKeyDown={(event) => event.key === "Enter" && void submit()}
        />
      </Field>
      <p className="muted small">
        Không thấy máy chủ? Nhập địa chỉ hiện trên cửa sổ máy chủ; trên máy đó, cho phép cổng 8765 đi qua tường lửa nếu được hỏi.
      </p>
      <div className="dialog-actions">
        <Button variant="primary" onClick={() => void submit()} disabled={busy === "pair"}>
          Ghép cặp
        </Button>
      </div>
    </>
  );
}
