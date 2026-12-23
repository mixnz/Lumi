"""The screens and windows that can be captured."""

from dataclasses import dataclass
from typing import Protocol


@dataclass(frozen=True)
class SourceInfo:
    id: str  # "monitor:<index>" (1-based) or "window:<hwnd>"
    kind: str  # "monitor" | "window"
    title: str
    width: int
    height: int
    minimized: bool = False  # a window that is minimized now (it shows nothing until it is opened again)

    def to_dict(self) -> dict:
        return {
            "id": self.id, "kind": self.kind, "title": self.title,
            "width": self.width, "height": self.height, "minimized": self.minimized,
        }


class SourceLister(Protocol):
    def list_sources(self) -> list[SourceInfo]: ...


def parse_source_id(source_id: str) -> tuple[str, int]:
    """Split ``"monitor:2"`` into ``("monitor", 2)``; raise ``ValueError`` if malformed."""
    kind, _, number = source_id.partition(":")
    if kind not in ("monitor", "window") or not number.isdigit() or int(number) < 1:
        raise ValueError(f"Unknown source {source_id!r}.")
    return kind, int(number)


class WindowsSourceLister:
    def list_sources(self) -> list[SourceInfo]:
        from lumi.capture import win32

        win32.ensure_dpi_aware()
        sources = [
            SourceInfo(f"monitor:{m.index}", "monitor", f"Screen {m.index}", m.width, m.height)
            for m in win32.list_monitors()
        ]
        for hwnd, title, (width, height), minimized in win32.list_windows():
            sources.append(SourceInfo(f"window:{hwnd}", "window", title, width, height, minimized))
        return sources
