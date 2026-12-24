"""What "start reading" means for the active profile: the screen or the sound of a window."""

from collections.abc import Callable

from lumi.listen.source import AUDIO_SOURCE

SCREEN = "screen"
AUDIO = "audio"
# where an audio line is drawn, as shares of the listened window: near the bottom, centred
_SUBTITLE_X, _SUBTITLE_Y, _SUBTITLE_W, _SUBTITLE_H = 0.15, 0.86, 0.70, 0.12


class WatchSwitch:
    """``start`` / ``stop`` / ``status`` of the source the profile asks for; the other one rests."""

    def __init__(self, ocr_source, listen_source) -> None:
        self._screen = ocr_source
        self._listen = listen_source
        self._kind = SCREEN

    def select(self, kind: str) -> None:
        if kind != self._kind:
            self._current().stop()
            self._kind = kind

    @property
    def kind(self) -> str:
        return self._kind

    def _current(self):
        return self._listen if self._kind == AUDIO else self._screen

    def start(self, source_id: str | None = None) -> None:
        """``source_id`` names the window to hear; the screen source has its own capture."""
        if self._kind == AUDIO:
            self._listen.start(source_id)
        else:
            self._screen.start()

    def stop(self) -> None:
        self._screen.stop()
        self._listen.stop()

    def status(self) -> dict:
        return self._current().status()


def overlay_locator(screen_boxes: Callable, listen_source, area_of: Callable[[str], tuple | None]) -> Callable:
    """Where the overlay draws the lines of a region, or those heard from the listened window."""

    def locate(name: str):
        source_id = listen_source.source_id
        if name != AUDIO_SOURCE or source_id is None:
            return screen_boxes(name)
        area = area_of(source_id)
        if area is None or area[2] <= area[0] or area[3] <= area[1]:  # gone, or minimized
            return None
        left, top, right, bottom = area
        width, height = right - left, bottom - top
        x, y = left + round(width * _SUBTITLE_X), top + round(height * _SUBTITLE_Y)
        return (x, y, x + round(width * _SUBTITLE_W), y + round(height * _SUBTITLE_H)), area

    return locate
