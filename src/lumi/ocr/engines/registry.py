"""Which engines there are, and the one instance of each per language."""

import importlib.util
import threading
from collections.abc import Callable

from lumi.languages import DEFAULT_LANGUAGE
from lumi.ocr.engines import rapidocr, vietocr
from lumi.ocr.engines.common import OcrEngine
from lumi.ocr.engines.windows import WindowsOcr


def _has(module: str) -> bool:
    try:
        return importlib.util.find_spec(module) is not None
    except (ImportError, ValueError):
        return False


class EngineRegistry:
    """Creates each engine on first use and keeps it (models are slow to load)."""

    def __init__(
        self,
        factories: dict[str, Callable[[], OcrEngine]],
        availability: dict[str, Callable[[], bool]] | None = None,
    ) -> None:
        self._factories = factories
        self._availability = availability or {}
        self._engines: dict[tuple[str, str], OcrEngine] = {}
        self._lock = threading.Lock()

    @classmethod
    def default(cls) -> "EngineRegistry":
        return cls(
            {  # the registry passes the language positionally; these two take a recognizer first
                "windows": WindowsOcr,
                "rapidocr": lambda language=DEFAULT_LANGUAGE: rapidocr.RapidOcr(language=language),
                "vietocr": lambda language=DEFAULT_LANGUAGE: vietocr.VietOcr(language=language),
            },
            {
                "windows": lambda: _has("winrt.windows.media.ocr"),
                "rapidocr": rapidocr.installed,
                "vietocr": vietocr.installed,
            },
        )

    def get(self, name: str, language: str = DEFAULT_LANGUAGE) -> OcrEngine:
        """Return the engine for ``language``; raises ``KeyError`` (unknown) or ``OcrUnavailableError``.

        A factory is called without arguments for the default language and with the language code otherwise.
        """
        with self._lock:
            key = (name, language)
            if key not in self._engines:
                factory = self._factories[name]
                self._engines[key] = factory() if language == DEFAULT_LANGUAGE else factory(language)
            return self._engines[key]

    def available(self) -> dict[str, bool]:
        """Whether each engine's packages are installed (does not load anything)."""
        return {name: self._availability.get(name, lambda: True)() for name in self._factories}
