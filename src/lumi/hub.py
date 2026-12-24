"""Fans events from worker threads out to the WebSocket clients."""

import asyncio


class EventHub:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._clients: dict[asyncio.Queue, bool] = {}  # queue -> may get the state

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self, sees_state: bool = True) -> asyncio.Queue:
        """``sees_state`` False: the client gets everything except ``state`` events."""
        queue: asyncio.Queue = asyncio.Queue()
        self._clients[queue] = sees_state
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._clients.pop(queue, None)

    @property
    def has_state_clients(self) -> bool:
        return any(self._clients.values())

    def publish(self, event: object) -> None:
        """Thread-safe. ``event`` is a dict or an object with ``to_dict()``."""
        data = event if isinstance(event, dict) else event.to_dict()
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        loop.call_soon_threadsafe(self._fan_out, data)

    def _fan_out(self, data: dict) -> None:
        for queue, sees_state in list(self._clients.items()):
            if sees_state or data.get("type") != "state":
                queue.put_nowait(data)
