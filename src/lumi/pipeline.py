"""Text in -> translate -> subtitle event -> speech queue.

Lines are processed one at a time, in arrival order, on one worker thread, because the
translation of a line uses the previous lines as context.
"""

import logging
import queue
import threading
from collections import deque
from collections.abc import Callable
from typing import Protocol

from lumi.events import ReadingInfo, SubtitleEvent
from lumi.translate.protect import translate_keeping
from lumi.translate.translator import TranslationError, Translator

logger = logging.getLogger(__name__)


class SpeechSink(Protocol):
    def enqueue(self, text: str) -> None: ...


class Pipeline:
    def __init__(
        self,
        translator: Translator,
        speech: SpeechSink,
        publish: Callable[[object], None],
        glossary: dict[str, str],
        context_lines: int,
        never_translate: list[str] | None = None,
        translate: bool = True,
    ) -> None:
        self._translate = translate
        self._translator = translator
        self._speech = speech
        self._publish = publish
        self._glossary = dict(glossary)
        self._never_translate = list(never_translate or [])
        self._recent: deque[tuple[str, str]] = deque(maxlen=context_lines)
        self._inbox: queue.Queue[tuple[str, bool, str | None, int, ReadingInfo | None] | None] = queue.Queue()
        self._generation = 0  # ``clear`` starts a new one: lines of an older one are dropped
        self._output = threading.Lock()  # a line is never half out when ``clear`` returns
        self._thread: threading.Thread | None = None

    def configure(
        self,
        translator: Translator,
        glossary: dict[str, str],
        never_translate: list[str],
        context_lines: int,
        translate: bool = True,
    ) -> None:
        """Switch to another setup (a profile): earlier lines are no longer context."""
        self._translator = translator
        self._glossary = dict(glossary)
        self._never_translate = list(never_translate)
        self._recent = deque(maxlen=context_lines)
        self._translate = translate

    def clear(self) -> None:
        """Drop the lines still waiting and the one being translated (another profile, another game)."""
        with self._output:
            self._generation += 1

    def process(
        self, text: str, speak: bool = True, source: str | None = None, generation: int | None = None,
        info: ReadingInfo | None = None,
    ) -> None:
        """Translate ``text`` now (blocking), publish the subtitle, then queue the speech."""
        if generation is None:
            generation = self._generation
        english = text.strip()
        if not english or generation != self._generation:
            return
        if not self._translate:  # already Vietnamese: show and speak it as read
            self._emit(generation, SubtitleEvent(english, english, spoken=speak, error=None, source=source, info=info))
            return
        recent = self._recent
        try:
            vietnamese = translate_keeping(
                self._translator, english, self._never_translate, self._glossary, list(recent)
            )
        except TranslationError as exc:
            logger.warning("Translation failed: %s", exc)
            self._emit(generation, SubtitleEvent(english, "", spoken=False, error=str(exc), source=source, info=info))
            return
        recent.append((english, vietnamese))
        self._emit(generation, SubtitleEvent(english, vietnamese, spoken=speak, error=None, source=source, info=info))

    def _emit(self, generation: int, event: SubtitleEvent) -> None:
        with self._output:
            if generation != self._generation:
                return
            self._publish(event)
            if event.spoken:
                self._speech.enqueue(event.vietnamese)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="lumi-pipeline", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._inbox.put(None)
        if self._thread is not None:
            self._thread.join(timeout)

    def submit(self, text: str, speak: bool = True, source: str | None = None, info: ReadingInfo | None = None) -> None:
        """Queue ``text`` for the worker thread (returns at once)."""
        self._inbox.put((text, speak, source, self._generation, info))

    def _run(self) -> None:
        while True:
            item = self._inbox.get()
            if item is None:
                return
            try:
                self.process(*item)
            except Exception:  # one bad line must not kill the worker
                logger.exception("Unexpected pipeline error")
