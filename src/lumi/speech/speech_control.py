"""The speech side of the application: which engine speaks (on this PC or on a paired server) and its queue."""

import logging
import threading
from collections.abc import Callable
from typing import Any

from lumi.config import ENGINE_CHOICES, Settings
from lumi.speech.ducking import Ducker
from lumi.speech.engine_host import EngineBusyError, EngineHost
from lumi.events import SkippedEvent
from lumi.speech.remote.remote_speech import (
    FallbackSynthesizer, RemoteConfigStore, RemoteSpeechError, RemoteSynthesizer, fetch_info, pair_with,
)
from lumi.speech.remote.speech_discovery import Discovery, ZeroconfDiscovery
from lumi.speech.speech_queue import AudioPlayer, SpeechQueue
from lumi.speech.voice_choice import VoiceChoice

logger = logging.getLogger(__name__)

REMOTE_ENGINE = "remote"  # the speech engine of a paired speech server instead of one on this PC
ENGINES = (*ENGINE_CHOICES, REMOTE_ENGINE)


def _line(text: str) -> int | None:
    """The number of a line queued by the pipeline, else None."""
    trace = getattr(text, "trace", None)
    return trace.number if trace else None


class SpeechRouter:
    """Sends lines to the current speech queue; reports a skip while no engine is ready."""

    def __init__(self, publish: Callable[[object], None]) -> None:
        self._publish = publish
        self._lock = threading.Lock()
        self._queue: SpeechQueue | None = None
        self._max_waiting: int | None = None

    def attach(self, queue: SpeechQueue) -> None:
        with self._lock:
            queue.max_waiting = self._max_waiting
            self._queue = queue

    @property
    def max_waiting(self) -> int | None:
        """See ``SpeechQueue.max_waiting``; kept when the engine changes."""
        return self._max_waiting

    @max_waiting.setter
    def max_waiting(self, value: int | None) -> None:
        with self._lock:
            self._max_waiting = value
            if self._queue is not None:
                self._queue.max_waiting = value

    def detach(self) -> None:
        with self._lock:
            queue, self._queue = self._queue, None
        if queue is not None:
            queue.stop()

    def clear(self) -> None:
        """Drop the lines still waiting to be spoken."""
        with self._lock:
            queue = self._queue
        if queue is not None:
            queue.clear()

    def enqueue(self, text: str) -> None:
        with self._lock:
            queue = self._queue
        if queue is None:
            self._publish(SkippedEvent(text, "The speech engine is not ready.", _line(text)))
        else:
            queue.enqueue(text)

    @property
    def waiting(self) -> int:
        with self._lock:
            return self._queue.waiting if self._queue is not None else 0


class SpeechControl:
    """``publish(event)`` sends pipeline events (skips), ``broadcast`` sends page events (engine, speech status);
    ``on_line`` is told when a line starts and ends (the subtitle follows the voice)."""

    def __init__(
        self,
        settings: Settings,
        engine_factory: Callable[[str], object],
        player: AudioPlayer,
        publish: Callable[[object], None],
        broadcast: Callable[[object], None],
        on_line: Callable[[str, str, float], None],
        ducker: Ducker | None = None,
        remote_synth_factory: Callable[[Any], Any] | None = None,
        pair_func: Callable[[str, str], Any] | None = None,
        discovery: Discovery | None = None,
        info_func: Callable[[str], dict] | None = None,
        on_audio: Callable[[int], None] = lambda line: None,
    ) -> None:
        self._settings = settings
        self._engine_factory = engine_factory
        self._player = player
        self._publish = publish
        self._broadcast = broadcast
        self._on_line = on_line
        self._on_audio = on_audio
        self._ducker = ducker
        self._remote_synth_factory = remote_synth_factory
        self._pair_func = pair_func
        self._discovery = discovery
        self._info_func = info_func
        self._voice_choice = VoiceChoice(settings.data_dir / "voice.json", ENGINES)
        self._remote_store = RemoteConfigStore(settings.data_dir / "speech_remote.json")
        self._loaded_local: object | None = None  # a local engine that is loaded stays the fallback of the server
        self.router = SpeechRouter(publish)
        self.host = EngineHost(
            self._build_engine,
            on_ready=self._on_ready,
            on_unload=self.router.detach,
            on_change=lambda status: broadcast({"type": "engine", **status}),
        )

    # ------------------------------------------------------------------ the engine
    def _build_engine(self, profile: str):
        if profile != REMOTE_ENGINE:
            self._loaded_local = None  # the previous local engine is dropped, not kept beside the new one
            self._loaded_local = self._engine_factory(profile)
            return self._loaded_local
        config = self._remote_store.get()
        if config is None:
            raise RuntimeError("No speech server is paired. Pair one in the settings first.")
        remote = (self._remote_synth_factory or RemoteSynthesizer)(config)
        synthesizer = FallbackSynthesizer(remote, lambda: self._loaded_local)  # never loads a model itself
        synthesizer.list_preset_voices()  # checks the token and that the server is ready
        return synthesizer

    def _on_ready(self, synthesizer, profile: str) -> None:
        self._voice_choice.set(profile)  # loaded again at the next start
        voice = self._settings.voice or synthesizer.list_preset_voices()[0][1]
        queue = SpeechQueue(
            synthesizer,
            self._player,
            voice,
            speed_step=self._settings.speed_step,
            speed_cap=self._settings.speed_cap,
            on_status=self._broadcast,
            on_skipped=lambda text, error: self._publish(SkippedEvent(text, error, _line(text))),
            ducker=self._ducker,
            on_line=self._on_line,
            on_audio=self._on_audio,
        )
        queue.start()
        self.router.attach(queue)

    def load_remembered(self) -> None:
        engine = self._settings.engine or self._voice_choice.get()
        if engine:
            self.host.load(engine)

    def stop(self) -> None:
        self.router.detach()

    # ------------------------------------------------------------------ the paired server
    def server_view(self) -> dict:
        config = self._remote_store.get()
        return {
            "paired": config is not None,
            "name": config.name if config else None,
            "url": config.url if config else None,
            "active": self.host.status()["profile"] == REMOTE_ENGINE,
        }

    def pair(self, address: str, code: str) -> None:
        """Raises ``ValueError`` (address) or ``RemoteSpeechError`` (the server's reason)."""
        self._remote_store.save((self._pair_func or pair_with)(address, code))
        status = self.host.status()
        if status["profile"] == REMOTE_ENGINE and status["state"] in ("ready", "failed"):
            try:
                self.host.load(REMOTE_ENGINE)  # the new server is used at once
            except EngineBusyError:
                pass

    def unpair(self) -> None:
        """Raises ``EngineBusyError`` while the remote engine is loading."""
        if self.host.status()["profile"] == REMOTE_ENGINE:
            self.host.unload()  # the page shows "no engine" until another one is chosen
        self._remote_store.clear()

    def discover(self) -> list[dict]:
        """Speech servers announcing themselves on this network (listens for a few seconds)."""
        try:
            found = (self._discovery or ZeroconfDiscovery()).browse()
        except Exception as exc:  # noqa: BLE001 - no network or no multicast: the user types the address instead
            logger.warning("Looking for speech servers failed: %s", exc)
            found = []
        return [{"name": item.name, "address": item.address, "profile": item.profile} for item in found]

    def server_status(self, address: str = "") -> dict | None:
        """What the server at ``address`` (empty: the paired one) is doing; None when there is no address."""
        config = self._remote_store.get()
        target = address or (config.url if config else "")
        if not target:
            return None
        try:
            info = (self._info_func or fetch_info)(target)
        except (RemoteSpeechError, ValueError) as exc:
            return {"reachable": False, "error": str(exc)}
        return {
            "reachable": True, "name": info.get("name"), "profile": info.get("profile"),
            "state": info.get("state"), "error": info.get("error"),
        }
