import { Button } from "../../components/ui";
import type { FoundServer } from "../../lib/types";

/** The servers found on the network; picking one hands over its address. */
export function FoundServers({ servers, onPick, detail = "Giọng" }: { servers: FoundServer[]; onPick: (server: FoundServer) => void; detail?: string }) {
  return (
    <>
      {servers.map((server) => (
        <Button key={server.address} title={server.profile ? `${detail}: ${server.profile}` : undefined} onClick={() => onPick(server)}>
          {server.name} ({server.address})
        </Button>
      ))}
    </>
  );
}
