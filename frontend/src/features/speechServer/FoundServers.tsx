import { Button } from "../../components/ui";
import type { FoundServer } from "../../lib/types";

/** The servers found on the network; picking one hands over its address. */
export function FoundServers({ servers, onPick }: { servers: FoundServer[]; onPick: (server: FoundServer) => void }) {
  return (
    <>
      {servers.map((server) => (
        <Button key={server.address} title={server.profile ? "Giọng: " + server.profile : undefined} onClick={() => onPick(server)}>
          {server.name} ({server.address})
        </Button>
      ))}
    </>
  );
}
