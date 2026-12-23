import { Card, Message } from "../../components/ui";
import { useMessage } from "../../hooks/useMessage";
import { PairedServer } from "./PairedServer";
import { PairForm } from "./PairForm";
import { useSpeechServer } from "./useSpeechServer";

export function SpeechServerCard() {
  const [message, show] = useMessage();
  const server = useSpeechServer(show);

  return (
    <Card
      id="speech-server"
      title="Máy chủ giọng nói (máy khác)"
      hint="Để máy khác trong mạng nhà đọc giọng thay máy này: chạy chương trình “LumiSpeech” trên máy đó, rồi ghép cặp bằng mã 6 số hiện trên cửa sổ của nó. Sau khi ghép cặp, chọn “Máy chủ giọng nói” ở danh sách giọng phía trên rồi bấm “Nạp giọng”."
    >
      {server.view?.paired ? (
        <PairedServer view={server.view} status={server.status} onCheck={() => void server.check()} onUnpair={() => void server.unpair()} />
      ) : (
        <PairForm found={server.found} busy={server.busy} onFind={() => void server.find()} onPair={server.pair} />
      )}
      <Message message={message} />
    </Card>
  );
}
