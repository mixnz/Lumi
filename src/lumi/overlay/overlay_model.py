"""What the in-game subtitle shows at any moment, without drawing anything.

Each OCR region has a stack of lines. The newest line sits at the bottom, a new line pushes the
older ones up, and every line fades out on its own once its hold time is over (the longer the text,
the longer it stays). At most ``MAX_SHOWN`` lines are shown per region: further lines wait in a queue
and appear one by one as shown lines fade out, so nothing is dropped. Time is passed in, so this is
plain arithmetic and easy to test; ``overlay/overlay.py`` asks for a frame whenever something moves.
"""

from dataclasses import dataclass

SLIDE_S = 0.25  # older lines move up (or down to fill a gap) in this time
FADE_IN_S = 0.2
FADE_OUT_S = 0.45
ENTER_SHIFT = 14  # a new line rises this many pixels while it fades in
GAP = 6  # pixels between two lines
MAX_SHOWN = 3  # lines shown at once per region; the rest wait
HOLD_BASE_S = 2.5
HOLD_PER_CHAR_S = 0.06
HOLD_MAX_S = 12.0
WAITING_CAP_S = 30.0  # a spoken line waits for its turn this long at most (only if the speech reports never come)
SPEECH_SLACK_S = 5.0  # a line still playing this long after its audio should have ended hides anyway
AFTER_SPEECH_S = 2.0  # a spoken line stays this long after its audio ended
FAILED_HOLD_S = 5.0  # a line that could not be spoken stays this long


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
    def __init__(self, text: str, height: int, now: float, spoken: bool, shown: str | None = None) -> None:
        self.text, self.height = text, height  # ``text`` is what the speech reports name
        self.shown = text if shown is None else shown
        self.born = now
        self.live = False  # a caption still being heard: its text is rewritten
        # "timed": hides by itself; a spoken line is "waiting" for its audio, then "speaking" it
        self.state = "waiting" if spoken else "timed"
        self.expire = now + (WAITING_CAP_S if spoken else hold_seconds(text))
        self.reported = False  # the speech queue said something about it: ``expire`` is then a fixed time
        self.fade_start: float | None = None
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
        self.pending: list[_Line] = []  # waiting for a free place, oldest first

    def add(self, text: str, height: int, now: float, spoken: bool = False, shown: str | None = None) -> None:
        self._expire(now)
        self.pending.append(_Line(text, height, now, spoken, shown))
        self._release(now)

    def caption(self, text: str, height: int, now: float, final: bool) -> None:
        """Rewrite the line being heard, or start one; captions are shown at once, never queued."""
        self._expire(now)
        line = next((one for one in self.lines if one.live and not one.fading()), None)
        if line is None:
            line = _Line(text, height, now, spoken=False)
            self.lines.append(line)
            for old in [one for one in self.lines if not one.fading()][:-MAX_SHOWN]:
                old.fade_start = now
        line.text = line.shown = text
        line.height, line.live = height, not final
        line.expire = now + hold_seconds(text)
        self._retarget(now)

    def _release(self, now: float) -> None:
        """Show waiting lines while fewer than ``MAX_SHOWN`` are shown."""
        released = False
        while self.pending and sum(1 for line in self.lines if not line.fading()) < MAX_SHOWN:
            line = self.pending.pop(0)
            waited = now - line.born
            line.born, line.moved_at = now, now
            if line.reported:
                line.expire = max(line.expire, now + AFTER_SPEECH_S)  # its audio is playing or done
            else:
                line.expire += waited  # the hold time starts when it appears
            self.lines.append(line)
            released = True
        if released:
            self._retarget(now)

    def speech(self, text: str, from_state: str, to_state: str, expire: float) -> bool:
        """Move the oldest shown line of ``text`` that is in ``from_state`` on; False if there is none."""
        for line in [*self.lines, *self.pending]:
            if line.text == text and line.state == from_state and not line.fading():
                line.state, line.expire, line.reported = to_state, expire, True
                return True
        return False

    def _expire(self, now: float) -> None:
        changed = True
        while changed:  # a line released from the queue may itself have expired already
            changed = False
            for line in sorted(self.lines, key=lambda l: l.expire):  # in the order it happened, at the time it happened
                if not line.fading() and now >= line.expire:
                    line.fade_start = line.expire
                    self._retarget(line.expire)
                    self._release(line.expire)
                    changed = True
                    break
        self.lines = [line for line in self.lines if not line.done(now)]

    def _retarget(self, now: float) -> None:
        """Give every line that holds a slot its place; the newest takes the bottom."""
        slot = 0.0
        for line in reversed(self.lines):
            if line.fading():
                continue  # an expired line gives its place to the ones above it
            if line.up_to != slot:
                line.up_from, line.up_to, line.moved_at = line.up(now), slot, now
            slot += line.height + GAP

    def rows(self, now: float) -> list[Row]:
        self._expire(now)
        return [Row(line.shown, line.up(now), line.alpha(now), line.height) for line in self.lines]

    def busy(self, now: float) -> bool:
        return any(line.busy(now) for line in self.lines)

    def next_deadline(self, now: float) -> float | None:
        times = [line.expire for line in self.lines if not line.fading() and line.expire > now]
        return min(times, default=None)


class OverlayModel:
    def __init__(self) -> None:
        self._stacks: dict[str, _Stack] = {}

    def add(self, source: str, text: str, height: int, now: float, spoken: bool = False, shown: str | None = None) -> None:
        """A new line. ``spoken``: it is also being read aloud, so it stays until that is done.

        ``shown``: what to draw instead of ``text``.
        """
        self._stacks.setdefault(source, _Stack()).add(text, height, now, spoken, shown)

    def caption(self, source: str, text: str, height: int, now: float, final: bool) -> None:
        """Words as they are heard; ``final`` closes the line."""
        self._stacks.setdefault(source, _Stack()).caption(text, height, now, final)

    def speech_started(self, text: str, seconds: float, now: float) -> None:
        """The audio of ``text`` started and lasts ``seconds``."""
        for stack in self._stacks.values():
            if stack.speech(text, "waiting", "speaking", now + seconds + SPEECH_SLACK_S):
                return

    def speech_finished(self, text: str, now: float) -> None:
        for stack in self._stacks.values():
            if stack.speech(text, "speaking", "timed", now + AFTER_SPEECH_S):
                return

    def speech_failed(self, text: str, now: float) -> None:
        """``text`` could not be spoken: it hides after a while like any line."""
        for state in ("waiting", "speaking"):
            for stack in self._stacks.values():
                if stack.speech(text, state, "timed", now + FAILED_HOLD_S):
                    return

    def frame(self, now: float) -> dict[str, list[Row]]:
        """The rows to draw per region; regions with nothing left are dropped."""
        found = {source: stack.rows(now) for source, stack in self._stacks.items()}
        self._stacks = {source: stack for source, stack in self._stacks.items() if stack.lines or stack.pending}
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
