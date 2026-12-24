"""The listening source: the sound of the picked window, sentence by sentence, into the pipeline."""

import logging
import threading
from collections import deque
from collections.abc import Callable

import numpy as np

from lumi.screen.sources import parse_source_id

from .base import RATE, AudioCapture, CaptureError, SpeechRecognizer, VoiceDetector
from .model_files import ListenUnavailableError
from .segmenter import Segmenter

logger = logging.getLogger(__name__)

AUDIO_SOURCE = "audio"  # the ``source`` of the lines submitted to the pipeline
MAX_WAITING_S = 30.0  # audio the recognizer has not reached yet; older audio is dropped
NO_WINDOW = "Hồ sơ đọc âm thanh cần chọn một cửa sổ, không phải màn hình."
WINDOW_CLOSED = "Cửa sổ đang nghe đã đóng. Chọn lại rồi bắt đầu."


class ListenError(RuntimeError):
    """Listening cannot start; the message is shown to the user."""


class ListenSource:
    """``submit(text, speak, AUDIO_SOURCE)`` is called for every sentence heard.

    ``load_models`` returns ``(recognizer, detector)``; ``pid_of`` gives the process of a window
    source, or ``None`` once the window is gone.
    """

    def __init__(
        self,
        capture: AudioCapture,
        load_models: Callable[[], tuple[SpeechRecognizer, VoiceDetector]],
        submit: Callable[[str, bool, str], None],
        pid_of: Callable[[str], int | None],
        check_s: float = 0.5,
    ) -> None:
        self._capture = capture
        self._load_models = load_models
        self._submit = submit
        self._pid_of = pid_of
        self._check_s = check_s
        self._models: tuple[SpeechRecognizer, VoiceDetector] | None = None
        self._control = threading.Lock()  # one start or stop at a time
        self._lock = threading.Lock()  # the waiting audio and the generation
        self._waiting: deque[np.ndarray] = deque()
        self._waiting_samples = 0
        self._dropping = False
        self._generation = 0  # ``reset`` starts a new one
        self._arrived = threading.Event()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._error: str | None = None
        self._source_id: str | None = None

    @property
    def source_id(self) -> str | None:
        """The window being heard, while it is."""
        return self._source_id if self.status()["watching"] else None

    def start(self, source_id: str | None) -> None:
        with self._control:
            self._halt()
            self._error = None
            try:
                segmenter = self._open(source_id)
            except ListenError as exc:
                self._error = str(exc)
                raise
            self._stop = threading.Event()
            self._thread = threading.Thread(
                target=self._run, args=(source_id, segmenter, self._stop), name="listen", daemon=True
            )
            self._source_id = source_id
            self._thread.start()

    def _open(self, source_id: str | None) -> Segmenter:
        """Load the models and start the capture; raises ``ListenError``."""
        try:
            kind = parse_source_id(source_id or "")[0]
        except ValueError:
            kind = ""
        if kind != "window":
            raise ListenError(NO_WINDOW)
        pid = self._pid_of(source_id)
        if pid is None:
            raise ListenError(WINDOW_CLOSED)
        try:
            self._models = self._models or self._load_models()
        except ListenUnavailableError as exc:
            raise ListenError(str(exc)) from exc
        except Exception as exc:
            logger.exception("The speech models did not load")
            raise ListenError(f"Không nạp được mô hình nhận giọng nói: {exc}") from exc
        segmenter = Segmenter(*self._models)
        self.reset()
        try:
            self._capture.start(pid, self._hear)
        except CaptureError as exc:
            raise ListenError(f"Không nghe được ứng dụng này: {exc}") from exc
        return segmenter

    def stop(self) -> None:
        with self._control:
            self._halt()
            self._error = None

    def _halt(self) -> None:
        self._stop.set()
        self._capture.stop()
        self.reset()
        self._arrived.set()
        if self._thread is not None:
            self._thread.join(5)
            self._thread = None

    def reset(self) -> None:
        """Forget what was heard and not yet submitted (another profile, another game).

        Once this returns nothing heard before it is submitted any more.
        """
        with self._lock:
            self._generation += 1
            self._waiting.clear()
            self._waiting_samples = 0
            self._dropping = False

    def status(self) -> dict:
        watching = self._thread is not None and self._thread.is_alive() and not self._stop.is_set()
        return {"watching": watching, "error": self._error}

    @property
    def waiting_seconds(self) -> float:
        return self._waiting_samples / RATE

    def _hear(self, block: np.ndarray) -> None:
        """Called by the capture thread: only keep the block, the work is done elsewhere."""
        with self._lock:
            self._waiting.append(block)
            self._waiting_samples += block.size
            while self._waiting_samples > MAX_WAITING_S * RATE:
                self._waiting_samples -= self._waiting.popleft().size
                if not self._dropping:
                    self._dropping = True
                    logger.warning("Speech recognition is too slow: dropping the oldest audio")
        self._arrived.set()

    def _take(self) -> tuple[np.ndarray | None, int]:
        with self._lock:
            audio = np.concatenate(self._waiting) if self._waiting else None
            self._waiting.clear()
            self._waiting_samples = 0
            self._dropping = False
            return audio, self._generation

    def _run(self, source_id: str, segmenter: Segmenter, stop: threading.Event) -> None:
        current = self._generation
        while not stop.is_set():
            self._arrived.wait(self._check_s)
            self._arrived.clear()
            problem = self._problem(source_id)
            if problem:
                logger.warning("Listening stopped: %s", problem)
                self._error = problem
                stop.set()
                self._capture.stop()
                return
            audio, generation = self._take()
            if generation != current:
                current = generation
                segmenter.reset()
            if audio is None or stop.is_set():
                continue
            try:
                lines = segmenter.feed(audio)
                with self._lock:  # ``reset`` waits here, so an old line cannot slip in after it
                    if generation == self._generation:
                        for line in lines:
                            self._submit(line, True, AUDIO_SOURCE)
                if lines:
                    self._error = None
            except Exception as exc:  # one bad piece of audio must not end the listening
                logger.exception("Speech recognition failed")
                self._error = f"Lỗi nhận giọng nói: {exc}"
                segmenter.reset()

    def _problem(self, source_id: str) -> str | None:
        if self._capture.error:
            return f"Không nghe được ứng dụng này nữa: {self._capture.error}"
        if self._pid_of(source_id) is None:
            return WINDOW_CLOSED
        return None
