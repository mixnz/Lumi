"""Tells the page when something it shows has changed, so that the page does not keep asking.

The state is read once a second, and at once after a request that changed something; it is sent only
when it differs. ``revision`` counts those requests: a new value means the settings, profiles or keys
may have changed (in this window or another) and are worth reading again.
"""

import asyncio
import logging
import uuid
from collections.abc import Callable

logger = logging.getLogger(__name__)

INTERVAL_S = 1.0
_READING = ("GET", "HEAD", "OPTIONS")


class StateMonitor:
    """``read()`` returns the state as a dict; ``publish(event)`` sends it to the clients; nothing is
    read while ``listening()`` is false."""

    def __init__(
        self,
        read: Callable[[], dict],
        publish: Callable[[dict], None],
        listening: Callable[[], bool],
        interval: float = INTERVAL_S,
    ) -> None:
        self._read = read
        self._publish = publish
        self._listening = listening
        self._interval = interval
        self._run_id = uuid.uuid4().hex[:8]  # so that a restarted server never repeats a revision
        self._changes = 0
        self._last: dict | None = None
        self._wake: asyncio.Event | None = None

    def snapshot(self) -> dict:
        return {"type": "state", "revision": f"{self._run_id}-{self._changes}", **self._read()}

    def changed(self) -> None:
        """A request changed something (call from the event loop)."""
        self._changes += 1
        if self._wake is not None:
            self._wake.set()

    def forget(self) -> None:
        """Send the next state even if it looks unchanged (a client just joined)."""
        self._last = None

    async def check(self) -> None:
        if not self._listening():
            self._last = None
            return
        state = await asyncio.to_thread(self.snapshot)
        if state != self._last:
            self._last = state
            self._publish(state)

    async def run(self) -> None:
        self._wake = asyncio.Event()
        while True:
            try:
                await asyncio.wait_for(self._wake.wait(), self._interval)
            except TimeoutError:
                pass
            self._wake.clear()
            try:
                await self.check()
            except Exception:
                logger.exception("Reading the state failed")


class ChangeCounter:
    """ASGI middleware: tells the monitor about every successful request that is not only reading."""

    def __init__(self, app, monitor: StateMonitor) -> None:
        self._app = app
        self._monitor = monitor

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] in _READING:
            await self._app(scope, receive, send)
            return

        async def counting_send(message) -> None:
            if message["type"] == "http.response.start" and message["status"] < 400:
                self._monitor.changed()
            await send(message)

        await self._app(scope, receive, counting_send)
