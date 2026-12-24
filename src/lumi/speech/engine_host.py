"""Holds the speech engine: loads it in the background and reports its state."""

import gc
import logging
import threading
from collections.abc import Callable

logger = logging.getLogger(__name__)


class EngineBusyError(RuntimeError):
    """An engine is already loading."""


def _free_accelerator_memory() -> None:
    """Best effort: return the memory of a dropped engine to the GPU."""
    gc.collect()
    import sys

    torch = sys.modules.get("torch")
    if torch is not None and torch.cuda.is_available():
        torch.cuda.empty_cache()


class EngineHost:
    """States: ``none`` -> ``loading`` -> ``ready`` | ``failed``.

    ``factory(profile)`` builds the synthesizer (may download and takes a while).
    ``on_unload()`` runs before a load starts so the speech queue releases the old engine;
    ``on_ready(synthesizer, profile)`` runs when the new one is usable.
    """

    def __init__(
        self,
        factory: Callable[[str], object],
        on_ready: Callable[[object, str], None],
        on_unload: Callable[[], None] = lambda: None,
        on_change: Callable[[dict], None] = lambda status: None,
    ) -> None:
        self._factory = factory
        self._on_ready = on_ready
        self._on_unload = on_unload
        self._on_change = on_change
        self._lock = threading.Lock()
        self._state = "none"
        self._profile: str | None = None
        self._error: str | None = None
        self._thread: threading.Thread | None = None

    def status(self) -> dict:
        with self._lock:
            return {"state": self._state, "profile": self._profile, "error": self._error}

    def load(self, profile: str) -> None:
        with self._lock:
            if self._state == "loading":
                raise EngineBusyError("An engine is already loading.")
            self._state, self._profile, self._error = "loading", profile, None
        try:
            self._on_unload()
        except Exception as exc:  # never stay stuck in "loading"
            logger.exception("Unloading the previous engine failed")
            with self._lock:
                self._state, self._error = "failed", str(exc) or exc.__class__.__name__
            self._on_change(self.status())
            return
        _free_accelerator_memory()
        self._on_change(self.status())
        self._thread = threading.Thread(target=self._run, args=(profile,), name="lumi-engine", daemon=True)
        self._thread.start()

    def unload(self) -> None:
        """Back to ``none``: the speech queue is released and the page shows that no engine is loaded."""
        with self._lock:
            if self._state == "loading":
                raise EngineBusyError("An engine is loading.")
            self._state, self._profile, self._error = "none", None, None
        self._on_unload()
        self._on_change(self.status())

    def join(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self, profile: str) -> None:
        try:
            synthesizer = self._factory(profile)
            self._on_ready(synthesizer, profile)  # "ready" means lines can be spoken
        except Exception as exc:
            logger.exception("Loading the %s engine failed", profile)
            with self._lock:
                self._state, self._error = "failed", str(exc) or exc.__class__.__name__
            self._on_change(self.status())
            return
        with self._lock:
            self._state = "ready"
        self._on_change(self.status())
