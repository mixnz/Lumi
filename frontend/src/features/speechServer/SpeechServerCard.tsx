import { useState } from "react";

import { Button, Card, Dialog, Message, SettingRow } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { PairedServer } from "./PairedServer";
import { PairForm } from "./PairForm";
import { useSpeechServer } from "./useSpeechServer";

const HELP =
  "Để máy khác trong mạng nhà đọc giọng thay máy này: chạy chương trình “LumiSpeech” trên máy đó, rồi ghép cặp bằng mã 6 số hiện trên cửa sổ của nó. Sau đó chọn “Máy chủ giọng nói” ở danh sách giọng và bấm “Nạp giọng”.";

export function SpeechServerCard() {
  const [message, show] = useMessage();
  const server = useSpeechServer(show);
  const [pairing, setPairing] = useState(false);

  const pair = async (address: string, code: string) => {
    const done = await server.pair(address, code);
    if (done) setPairing(false);
    return done;
  };

  return (
    <Card id="speech-server">
      {server.view?.paired ? (
        <PairedServer view={server.view} status={server.status} help={HELP} onCheck={() => void server.check()} onUnpair={() => void server.unpair()} />
      ) : (
        <SettingRow label="Máy chủ giọng nói trên máy khác" description="Chưa ghép cặp" help={HELP}>
          <Button onClick={() => setPairing(true)}>Ghép cặp…</Button>
        </SettingRow>
      )}
      {pairing ? (
        <Dialog title="Ghép cặp máy chủ giọng nói" onClose={() => setPairing(false)}>
          <PairForm found={server.found} busy={server.busy} onFind={() => void server.find()} onPair={pair} />
          <Message message={message} />
        </Dialog>
      ) : (
        <Message message={message} />
      )}
    </Card>
  );
}
