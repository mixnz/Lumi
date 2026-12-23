// One WebSocket to /ws for every component: components subscribe by event type.

export type Handler = (event: any) => void;

export interface SocketLike {
  onopen: (() => void) | null;
  onmessage: ((message: { data: string }) => void) | null;
  onclose: (() => void) | null;
}

export class EventStream {
  private socket: SocketLike | null = null;
  private handlers = new Map<string, Set<Handler>>();
  private reconnects = new Set<() => void>();
  private opened = false;
  private statusHandlers = new Set<(connected: boolean) => void>();
  connected = false;

  constructor(
    private readonly open: () => SocketLike,
    private readonly retryMs = 1500,
  ) {}

  /** Calls ``handler`` for every event of ``type``. Returns the function that stops it. */
  on(type: string, handler: Handler): () => void {
    this.connect();
    const set = this.handlers.get(type) ?? new Set<Handler>();
    set.add(handler);
    this.handlers.set(type, set);
    return () => set.delete(handler);
  }

  /** Calls ``handler`` each time the connection comes back after it was lost (the server restarted). */
  onReconnect(handler: () => void): () => void {
    this.connect();
    this.reconnects.add(handler);
    return () => this.reconnects.delete(handler);
  }

  /** Calls ``handler`` with true when the connection opens and false when it is lost; also once now. */
  onStatus(handler: (connected: boolean) => void): () => void {
    this.connect();
    this.statusHandlers.add(handler);
    handler(this.connected);
    return () => this.statusHandlers.delete(handler);
  }

  private setConnected(connected: boolean): void {
    this.connected = connected;
    this.statusHandlers.forEach((handler) => handler(connected));
  }

  private connect(): void {
    if (this.socket) return;
    const socket = this.open();
    this.socket = socket;
    socket.onopen = () => {
      this.setConnected(true);
      if (this.opened) this.reconnects.forEach((handler) => handler());
      this.opened = true;
    };
    socket.onmessage = (message) => {
      let event: { type?: string };
      try {
        event = JSON.parse(message.data);
      } catch {
        return;
      }
      if (event.type) this.handlers.get(event.type)?.forEach((handler) => handler(event));
    };
    socket.onclose = () => {
      this.socket = null;
      this.setConnected(false);
      setTimeout(() => this.connect(), this.retryMs);
    };
  }
}

let shared: EventStream | null = null;

export function eventStream(): EventStream {
  shared ??= new EventStream(() => new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host + "/ws") as SocketLike);
  return shared;
}
