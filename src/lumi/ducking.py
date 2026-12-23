"""Lowers the volume of the other programs while Lumi speaks, and brings it back smoothly.

``Ducker`` holds the logic (ramps, which programs, recovery) and talks to the system through a
``VolumeBackend``, so another platform only needs a new backend. ``tick`` does one step of the
ramp and is driven by a thread, or directly by tests with a fake clock.
"""

import json
import logging
import os
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

logger = logging.getLogger(__name__)

DOWN_SECONDS = 0.25  # time to go from full volume to the ducked volume
UP_SECONDS = 0.6  # time to come back
HOLD_SECONDS = 0.7  # after the last line: wait this long before coming back, lines often follow each other
SCAN_SECONDS = 0.25  # how often programs that started playing meanwhile are looked for
TICK_SECONDS = 0.02
MAX_STEP_SECONDS = 0.1  # a stalled thread must not make the volume jump
CHANGED_BY_USER = 0.03  # a program volume that moved this much is the user's doing, not ours


class Session(Protocol):
    """One program's audio session."""

    key: str

    def get(self) -> float: ...

    def set(self, volume: float) -> None: ...


class VolumeBackend(Protocol):
    def open(self) -> None: ...

    def close(self) -> None: ...

    def sessions(self) -> list[Session]:
        """The programs that play sound now, without Lumi itself."""
        ...


class Ducker(Protocol):
    def engage(self) -> None:
        """Lumi starts speaking: lower the others."""
        ...

    def release(self) -> None:
        """Lumi has nothing more to say: bring them back (after a short hold)."""
        ...


class NullDucker:
    def engage(self) -> None:
        pass

    def release(self) -> None:
        pass


def _smooth(x: float) -> float:
    return x * x * (3 - 2 * x)


class VolumeDucker:
    def __init__(
        self,
        backend: VolumeBackend,
        enabled: Callable[[], bool],
        level: Callable[[], float],
        state_path: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        """``level()`` is the volume (0-1) the other programs are lowered to."""
        self._backend = backend
        self._enabled = enabled
        self._level = level
        self._state_path = state_path
        self._clock = clock
        self._lock = threading.RLock()
        self._wake = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._ducking = False  # the wish: lowered (True) or normal (False)
        self._release_at: float | None = None
        self._amount = 0.0  # how far the ramp has come, 0 normal .. 1 fully lowered
        self._last_tick: float | None = None
        self._next_scan = 0.0
        self._sessions: dict[str, Session] = {}
        self._original: dict[str, float] = {}
        self._applied: dict[str, float] = {}
        self._factor = 1.0

    # -- the two calls the speech queue makes

    def engage(self) -> None:
        if not self._enabled():
            return
        with self._lock:
            self._ducking = True
            self._release_at = None
        self._wake.set()

    def release(self) -> None:
        with self._lock:
            if self._ducking:
                self._release_at = self._clock() + HOLD_SECONDS
        self._wake.set()

    # -- one step

    def busy(self) -> bool:
        with self._lock:
            return self._ducking or self._amount > 0 or bool(self._original)

    def tick(self, now: float) -> None:
        with self._lock:
            step = 0.0 if self._last_tick is None else min(now - self._last_tick, MAX_STEP_SECONDS)
            self._last_tick = now
            if self._ducking and not self._enabled():
                self._ducking = False
            if self._ducking and self._release_at is not None and now >= self._release_at:
                self._ducking = False
            if self._ducking:
                self._amount = min(1.0, self._amount + step / DOWN_SECONDS)
            else:
                self._amount = max(0.0, self._amount - step / UP_SECONDS)
            if self._amount > 0:
                if now >= self._next_scan:
                    self._scan()
                    self._next_scan = now + SCAN_SECONDS
                self._factor = 1.0 - _smooth(self._amount) * (1.0 - min(max(self._level(), 0.0), 1.0))
                self._apply()
            elif self._original:
                self._restore_all()
            if not self._ducking and self._amount == 0:
                self._last_tick = None

    def _scan(self) -> None:
        try:
            found = self._backend.sessions()
        except Exception:  # noqa: BLE001 - the audio service can hiccup; try again next time
            logger.warning("Could not list audio sessions", exc_info=True)
            return
        changed = False
        for session in found:
            if session.key in self._original:
                self._sessions[session.key] = session
                continue
            try:
                self._original[session.key] = session.get()
            except Exception:  # noqa: BLE001 - the session ended meanwhile
                continue
            self._sessions[session.key] = session
            changed = True
        if changed:
            self._save_state()

    def _apply(self) -> None:
        for key, session in list(self._sessions.items()):
            try:
                current = session.get()
                applied = self._applied.get(key)
                if applied is not None and abs(current - applied) > CHANGED_BY_USER:
                    # The user moved this program's slider while it was lowered: what they set is its new normal.
                    self._original[key] = current
                value = self._original[key] * self._factor
                session.set(value)
                self._applied[key] = value
            except Exception:  # noqa: BLE001 - the program closed
                self._forget(key)

    def _forget(self, key: str) -> None:
        self._sessions.pop(key, None)
        self._original.pop(key, None)
        self._applied.pop(key, None)

    def _restore_all(self) -> None:
        for key, session in list(self._sessions.items()):
            try:
                session.set(self._original[key])
            except Exception:  # noqa: BLE001 - the program closed
                pass
        self._sessions.clear()
        self._original.clear()
        self._applied.clear()
        self._factor = 1.0
        self._save_state()

    # -- recovery after a crash

    def _save_state(self) -> None:
        if self._state_path is None:
            return
        try:
            if not self._original:
                self._state_path.unlink(missing_ok=True)
                return
            self._state_path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._state_path.with_name(self._state_path.name + ".tmp")
            temp.write_text(json.dumps(self._original), encoding="utf-8")
            os.replace(temp, self._state_path)
        except OSError:
            logger.warning("Could not save the ducking state", exc_info=True)

    def recover(self) -> None:
        """Put back the volumes of a previous run that did not get to restore them."""
        if self._state_path is None or not self._state_path.is_file():
            return
        try:
            saved = json.loads(self._state_path.read_text(encoding="utf-8"))
            found = {s.key: s for s in self._backend.sessions()}
            for key, volume in saved.items():
                if key in found:
                    found[key].set(float(volume))
        except Exception:  # noqa: BLE001 - nothing more can be done
            logger.warning("Could not restore the volumes of the last run", exc_info=True)
        self._state_path.unlink(missing_ok=True)

    # -- thread

    def start(self) -> None:
        if self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="lumi-ducking", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 3.0) -> None:
        self._stop.set()
        self._wake.set()
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.join(timeout)

    def _run(self) -> None:
        try:
            self._backend.open()
        except Exception:  # noqa: BLE001 - no audio service: ducking stays off
            logger.warning("Volume ducking is not available", exc_info=True)
            return
        try:
            self.recover()
            while not self._stop.is_set():
                if not self.busy():
                    self._wake.wait()
                    self._wake.clear()
                    continue
                self.tick(self._clock())
                self._stop.wait(TICK_SECONDS)
        finally:
            with self._lock:
                self._ducking = False
                self._restore_all()
            self._backend.close()
