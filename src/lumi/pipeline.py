"""Text in -> translate -> subtitle event -> speech queue.

Lines are processed one at a time, in arrival order, on one worker thread, because the
translation of a line uses the previous lines as context.
"""

import logging
import queue
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import replace
from typing import Protocol

from lumi.events import LineEvent, ReadingInfo, SubtitleEvent
from lumi.timing import Trace, Traced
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
        self._inbox: queue.Queue[tuple | None] = queue.Queue()  # the arguments of ``process``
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
        info: ReadingInfo | None = None, trace: Trace | None = None,
    ) -> None:
        """Translate ``text`` now (blocking), publish the subtitle, then queue the speech."""
        if generation is None:
            generation = self._generation
        english = text.strip()
        if not english or generation != self._generation:
            if english and trace:
                trace.log("dropped: the profile changed")
            return
        trace = trace or Trace(english, source)
        trace.translating(self._inbox.qsize())
        if not self._translate:  # already Vietnamese: show and speak it as read
            trace.translated(english)
            self._emit(generation, SubtitleEvent(english, english, spoken=speak, error=None, source=source, info=info), trace)
            return
        recent = self._recent
        try:
            vietnamese = translate_keeping(
                self._translator, english, self._never_translate, self._glossary, list(recent)
            )
        except TranslationError as exc:
            logger.warning("Translation failed: %s", exc)
            trace.translation_failed(str(exc))
            self._emit(generation, SubtitleEvent(english, "", spoken=False, error=str(exc), source=source, info=info), trace)
            return
        recent.append((english, vietnamese))
        trace.translated(vietnamese)
        self._emit(generation, SubtitleEvent(english, vietnamese, spoken=speak, error=None, source=source, info=info), trace)

    def _emit(self, generation: int, event: SubtitleEvent, trace: Trace) -> None:
        with self._output:
            if generation != self._generation:
                trace.log("dropped: the profile changed")
                return
            self._publish(replace(event, line=trace.number))
            if event.spoken:
                self._speech.enqueue(Traced(event.vietnamese, trace))

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="lumi-pipeline", daemon=True)
        self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._inbox.put(None)
        if self._thread is not None:
            self._thread.join(timeout)

    def submit(self, text: str, speak: bool = True, source: str | None = None, info: ReadingInfo | None = None) -> None:
        """Queue ``text`` for the worker thread (returns at once)."""
        trace = Trace(text.strip(), source) if text.strip() else None
        if trace:
            self._publish(LineEvent(trace.number, text.strip()))
        self._inbox.put((text, speak, source, self._generation, info, trace))

    def _run(self) -> None:
        while True:
            item = self._inbox.get()
            if item is None:
                return
            try:
                self.process(*item)
            except Exception:  # one bad line must not kill the worker
                logger.exception("Unexpected pipeline error")
