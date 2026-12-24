"""The OCR source: watches the regions of the captured frame and submits new lines."""

import logging
import re
import threading
import time
from collections.abc import Callable

from lumi.events import ReadingInfo
from lumi.languages import DEFAULT_LANGUAGE, get_language
from lumi.ocr.readings.consensus import Deduper, collapse_repeats
from lumi.ocr.engines import OcrUnavailableError
from lumi.ocr.readings.hold import LineHold
from lumi.ocr.readings.read_log import READS
from lumi.ocr.readings.reader import read_region, reading_area
from lumi.ocr.image.tracker import RegionTracker
from lumi.screen.regions import Region, crop_box

logger = logging.getLogger(__name__)

MIN_LETTERS = 2  # fewer letters than this is noise, not a line
BLANK_FORGET_S = 2.0  # a line seen again after the region was empty this long is a new line
REREAD_S = 0.3  # how often a region with a held line is read again, changed or not
SOURCE_CLOSED = "The captured source was closed. Stop, then start again."
_LETTER = re.compile(r"[^\W\d_]")


class _Confidence:
    """Passes reads on to an engine and keeps the confidence of the last one (None if it gives none).

    Also tells how many readings the engine wants of one picture.
    """

    def __init__(self, engine) -> None:
        self._engine = engine
        self.readings: int = getattr(engine, "readings", 1)
        self.keep_confidence: float | None = getattr(engine, "keep_confidence", None)
        self.value: float | None = None

    def recognize(self, rgb) -> str:
        read = getattr(self._engine, "read", None)
        if read is None:
            return self._engine.recognize(rgb)
        reading = read(rgb)
        self.value = reading.confidence
        return reading.text


class _Watched:
    def __init__(self, region: Region, stable_s: float, quality: Callable[[str], float]) -> None:
        self.region = region
        self.tracker = RegionTracker(stable_s=stable_s)
        self.deduper = Deduper(threshold=0.9, memory=5, quality=quality)
        self.blank_since: float | None = None
        self.manual = region.mode == "manual"
        self.last_noise = ""
        self.has_text = False  # the last read found real text: look at the screen faster
        self.hold = LineHold(quality)
        self.read_at = 0.0


class OcrSource:
    """``submit(text, speak, region_name)`` is called for every new line found.

    While ``developer()`` is true a fourth argument, the ``ReadingInfo`` of the line, is passed too.
    """

    def __init__(
        self, grabber, engines, submit: Callable[..., None], developer: Callable[[], bool] = lambda: False
    ) -> None:
        self._developer = developer
        self._grabber = grabber
        self._engines = engines
        self._submit = submit
        self._lock = threading.RLock()
        self._watched: list[_Watched] = []
        self._poll_s = 0.25
        self._fast_poll_s = 0.1
        self._language = get_language(DEFAULT_LANGUAGE)
        self._keep: list[str] = []
        self._error: str | None = None
        self._scan: tuple[str, float] | None = None  # (region name, until) of a hotkey scan
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def configure(self, regions: list[Region], poll_ms: int, stable_ms: int, fast_poll_ms: int | None = None,
                  language: str = DEFAULT_LANGUAGE, keep: list[str] = ()) -> None:
        """Watch ``regions`` from now on (forgets everything seen before).

        ``poll_ms`` is the normal look interval; ``fast_poll_ms`` is used while a region holds real text.
        """
        fast_poll_ms = min(poll_ms, 100) if fast_poll_ms is None else fast_poll_ms
        if poll_ms < 1 or stable_ms < 1 or fast_poll_ms < 1:
            raise ValueError("poll_ms, stable_ms and fast_poll_ms must be positive.")
        with self._lock:
            self._language = get_language(language)
            self._keep = list(keep)
            self._poll_s = poll_ms / 1000
            self._fast_poll_s = min(fast_poll_ms, poll_ms) / 1000
            self._watched = [_Watched(r, stable_ms / 1000, self._quality) for r in regions]
            self._error = None
            self._scan = None

    def _quality(self, text: str) -> float:
        return self._language.quality(text, self._keep)

    def scan(self, region_name: str, seconds: float, now: float | None = None) -> bool:
        """Read the manual region ``region_name`` for ``seconds`` (the other regions rest meanwhile).

        What is on screen is read even if it has not changed, and a line read before may be read again.
        Returns False when no such manual region is watched.
        """
        now = time.monotonic() if now is None else now
        with self._lock:
            item = next((w for w in self._watched if w.manual and w.region.name == region_name), None)
            if item is None:
                return False
            item.tracker.reset()
            item.deduper.clear()
            item.hold.clear()
            item.blank_since, item.has_text = None, False
            self._scan = (region_name, now + seconds)
            return True

    def scanning(self, now: float | None = None) -> tuple[str, float] | None:
        """``(region name, seconds left)`` while a hotkey scan runs."""
        now = time.monotonic() if now is None else now
        with self._lock:
            if self._scan is not None and now < self._scan[1]:
                return self._scan[0], self._scan[1] - now
            return None

    def _due(self, now: float) -> list[_Watched]:
        """The regions to look at now: only the scanned one during a scan, else the automatic ones."""
        if self._scan is not None:
            return [w for w in self._watched if w.manual and w.region.name == self._scan[0]]
        return [w for w in self._watched if not w.manual]

    def tick(self, now: float | None = None) -> int:
        """Look at the latest frame once; returns how many lines were submitted."""
        now = time.monotonic() if now is None else now
        with self._lock:
            frame = self._grabber.latest()
            if frame is None:
                return 0
            height, width = frame.height, frame.width
            found = 0
            if self._scan is not None and now >= self._scan[1]:
                found += self._end_scan()
            for item in self._due(now):
                left, top, right, bottom = crop_box(item.region, width, height)
                changed = item.tracker.update(frame.channels[top:bottom, left:right], now)
                if not changed and not (item.hold.pending and now - item.read_at >= REREAD_S - 1e-6):
                    continue
                try:
                    area = reading_area((left, top, right, bottom), width, height)
                    x, y = area[0], area[1]
                    found += self._read(item, frame.rgb_of(area), (left - x, top - y, right - x, bottom - y), now)
                except Exception as exc:  # one failing region or engine must not stop the others
                    self._report(exc)
            return found

    def _end_scan(self) -> int:
        """Close an expired scan; a line still held is spoken, the user asked for this screen."""
        name, self._scan = self._scan[0], None
        return sum(self._release(item, item.hold.flush()) for item in self._watched if item.manual and item.region.name == name)

    def _read(self, item: _Watched, rgb, box, now: float) -> int:
        engine = _Confidence(self._engines.get(self._language.engine(item.region.engine), self._language.code))
        item.read_at = now
        text = self._language.clean(
            collapse_repeats(read_region(engine, rgb, box, engine.readings, self._quality), self._quality),
            self._keep,
        )
        self._error = None
        if text and not self._language.is_real(text, self._keep):
            self._log_read(item, "noise", text)
            self._note_noise(item, text)
            text = ""
        if not text:
            if item.has_text:  # the line went away; further empty reads say nothing new
                READS.info("%s: empty", item.region.name)
            item.has_text = False
            released = self._release(item, item.hold.blank(now))
            # A single empty read is often a flicker of the picture behind the text, not the end of
            # the line, so the memory is dropped only once the region stayed empty for a while.
            if item.blank_since is None:
                item.blank_since = now
            return released
        if item.blank_since is not None and now - item.blank_since >= BLANK_FORGET_S:
            item.deduper.clear()
        item.blank_since = None
        item.has_text = True
        if len(_LETTER.findall(text)) < MIN_LETTERS or item.deduper.seen(text):
            self._log_read(item, "repeat", text)
            item.hold.clear()  # the line on screen is one already spoken
            return 0
        item.hold.keep_confidence = engine.keep_confidence
        lines = item.hold.offer(text, engine.value, self._quality(text), now)
        if text not in lines:
            self._log_read(item, "held", text)
        return self._release(item, lines)

    def _release(self, item: _Watched, lines: list[str]) -> int:
        """Submit the lines the hold let go, unless already spoken; returns the number submitted."""
        count = 0
        for text in lines:
            if not item.deduper.accept(text):
                continue
            self._log_read(item, "new", text)
            paragraphs = [p for p in text.split(chr(10)) if p.strip()]  # each paragraph is translated, spoken and shown on its own
            for paragraph in paragraphs:
                extra = ()
                if self._developer():
                    extra = (ReadingInfo(item.hold.confidences.get(text), self._quality(paragraph)),)
                self._submit(paragraph, item.region.action == "speak", item.region.name, *extra)
            count += len(paragraphs)
        return count

    def _log_read(self, item: _Watched, outcome: str, text: str) -> None:
        READS.info("%s: %s quality=%.2f %r", item.region.name, outcome, self._quality(text), text)

    @staticmethod
    def _note_noise(item: _Watched, text: str) -> None:
        if text != item.last_noise:  # say it once per different text, not at every poll
            logger.info("Dropped %r in %s: no real word", text, item.region.name)
        item.last_noise = text

    def _report(self, exc: Exception) -> None:
        message = str(exc) or type(exc).__name__
        if message != self._error:
            logger.warning("OCR failed: %s", message, exc_info=not isinstance(exc, OcrUnavailableError))
        self._error = message

    def status(self) -> dict:
        thread = self._thread  # no lock: a slow OCR read must not block the status
        watching = thread is not None and thread.is_alive()
        closed = watching and self._grabber.source_id is None
        return {"watching": watching, "error": SOURCE_CLOSED if closed else self._error}

    def start(self) -> None:
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._run, name="lumi-ocr-source", daemon=True)
            self._thread.start()

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
        self._thread = None

    def _interval(self) -> float:
        with self._lock:
            if self._scan is not None and time.monotonic() < self._scan[1]:
                return self._fast_poll_s
            busy = any(w.has_text or w.hold.pending for w in self._watched if not w.manual)
            return self._fast_poll_s if busy else self._poll_s

    def _run(self) -> None:
        while not self._stop.is_set():
            started = time.monotonic()
            try:
                self.tick(started)
            except Exception:
                logger.exception("Unexpected OCR source error")
            self._stop.wait(max(self._interval() - (time.monotonic() - started), 0.01))
