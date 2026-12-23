"""Fans events from worker threads out to the WebSocket clients."""

import asyncio


class EventHub:
    def __init__(self) -> None:
        self._loop: asyncio.AbstractEventLoop | None = None
        self._clients: set[asyncio.Queue] = set()

    def bind_loop(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def subscribe(self) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue()
        self._clients.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue) -> None:
        self._clients.discard(queue)

    def publish(self, event: object) -> None:
        """Thread-safe. ``event`` is a dict or an object with ``to_dict()``."""
        data = event if isinstance(event, dict) else event.to_dict()
        loop = self._loop
        if loop is None or loop.is_closed():
            return
        loop.call_soon_threadsafe(self._fan_out, data)

    def _fan_out(self, data: dict) -> None:
        for queue in list(self._clients):
            queue.put_nowait(data)
