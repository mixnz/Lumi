"""What the in-game subtitle shows at any moment, without drawing anything.

Each OCR region has a stack of lines. The newest line sits at the bottom, a new line pushes the
older ones up, a line beyond the limit fades out, and every line fades out on its own once its
hold time is over (the longer the text, the longer it stays). Time is passed in, so this is
plain arithmetic and easy to test; ``overlay.py`` asks for a frame whenever something moves.
"""

from dataclasses import dataclass

SLIDE_S = 0.25  # older lines move up (or down to fill a gap) in this time
FADE_IN_S = 0.2
FADE_OUT_S = 0.45
ENTER_SHIFT = 14  # a new line rises this many pixels while it fades in
GAP = 6  # pixels between two lines
HOLD_BASE_S = 2.5
HOLD_PER_CHAR_S = 0.06
HOLD_MAX_S = 12.0


def hold_seconds(text: str) -> float:
    """How long a line stays on screen before it fades out."""
    return min(HOLD_BASE_S + HOLD_PER_CHAR_S * len(text), HOLD_MAX_S)


@dataclass(frozen=True)
class Row:
    text: str
    up: float  # pixels between the bottom of this line and the bottom of the stack (negative while entering)
    alpha: float  # 0 (gone) .. 1 (fully shown)
    height: int


def _clamp(value: float) -> float:
    return min(max(value, 0.0), 1.0)


class _Line:
    def __init__(self, text: str, height: int, now: float) -> None:
        self.text, self.height = text, height
        self.born = now
        self.expire = now + hold_seconds(text)
        self.fade_start: float | None = None
        self.evicted = False  # pushed out by newer lines (keeps its slot while it fades)
        self.up_from, self.up_to, self.moved_at = -float(ENTER_SHIFT), 0.0, now

    def up(self, now: float) -> float:
        t = _clamp((now - self.moved_at) / SLIDE_S)
        return self.up_from + (self.up_to - self.up_from) * (1 - (1 - t) ** 3)

    def alpha(self, now: float) -> float:
        shown = _clamp((now - self.born) / FADE_IN_S)
        if self.fade_start is None:
            return shown
        return shown * (1 - _clamp((now - self.fade_start) / FADE_OUT_S))

    def fading(self) -> bool:
        return self.fade_start is not None

    def done(self, now: float) -> bool:
        return self.fade_start is not None and now - self.fade_start >= FADE_OUT_S

    def busy(self, now: float) -> bool:
        if self.fade_start is not None:
            return True
        return now < self.born + FADE_IN_S or now < self.moved_at + SLIDE_S


class _Stack:
    def __init__(self) -> None:
        self.lines: list[_Line] = []  # oldest first

    def add(self, text: str, height: int, now: float, max_lines: int) -> None:
        self._expire(now)
        self.lines.append(_Line(text, height, now))
        active = [line for line in self.lines if not line.fading()]
        for line in active[: max(len(active) - max_lines, 0)]:
            line.fade_start, line.evicted = now, True
        self._retarget(now)

    def _expire(self, now: float) -> None:
        for line in sorted(self.lines, key=lambda l: l.expire):  # in the order it happened, at the time it happened
            if not line.fading() and now >= line.expire:
                line.fade_start = line.expire
                self._retarget(line.expire)
        self.lines = [line for line in self.lines if not line.done(now)]

    def _retarget(self, now: float) -> None:
        """Give every line that holds a slot its place; the newest takes the bottom."""
        slot = 0.0
        for line in reversed(self.lines):
            if line.fading() and not line.evicted:
                continue  # an expired line gives its place to the ones above it
            if line.up_to != slot:
                line.up_from, line.up_to, line.moved_at = line.up(now), slot, now
            slot += line.height + GAP

    def rows(self, now: float) -> list[Row]:
        self._expire(now)
        return [Row(line.text, line.up(now), line.alpha(now), line.height) for line in self.lines]

    def busy(self, now: float) -> bool:
        return any(line.busy(now) for line in self.lines)

    def next_deadline(self, now: float) -> float | None:
        times = [line.expire for line in self.lines if not line.fading() and line.expire > now]
        return min(times, default=None)


class OverlayModel:
    def __init__(self) -> None:
        self._stacks: dict[str, _Stack] = {}

    def add(self, source: str, text: str, height: int, now: float, max_lines: int) -> None:
        self._stacks.setdefault(source, _Stack()).add(text, height, now, max(max_lines, 1))

    def frame(self, now: float) -> dict[str, list[Row]]:
        """The rows to draw per region; regions with nothing left are dropped."""
        found = {source: stack.rows(now) for source, stack in self._stacks.items()}
        self._stacks = {source: stack for source, stack in self._stacks.items() if stack.lines}
        return {source: rows for source, rows in found.items() if rows}

    def busy(self, now: float) -> bool:
        """Something is moving or fading: draw again soon."""
        return any(stack.busy(now) for stack in self._stacks.values())

    def next_deadline(self, now: float) -> float | None:
        """The next moment a line must start to fade (``None`` when nothing is waiting)."""
        times = [t for t in (s.next_deadline(now) for s in self._stacks.values()) if t is not None]
        return min(times, default=None)

    def clear(self) -> None:
        self._stacks.clear()
