"""Events the pipeline publishes to the UI (sent as JSON over the WebSocket)."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class ReadingInfo:
    """How a line was read from the screen (developer mode)."""

    confidence: float | None  # the engine's, None when it gives none
    quality: float | None  # share of letters in known words


@dataclass(frozen=True)
class SubtitleEvent:
    english: str
    vietnamese: str
    spoken: bool  # False when the line was not queued for speech (translation failed)
    error: str | None = None
    source: str | None = None  # name of the OCR region the line came from
    info: ReadingInfo | None = None
    line: int | None = field(default=None, compare=False)  # the number its ``LineEvent`` had

    def to_dict(self) -> dict:
        return {
            "type": "subtitle",
            "english": self.english,
            "vietnamese": self.vietnamese,
            "spoken": self.spoken,
            "error": self.error,
            "source": self.source,
            "line": self.line,
        }


@dataclass(frozen=True)
class SkippedEvent:
    text: str  # the Vietnamese line that could not be spoken
    error: str
    line: int | None = None

    def to_dict(self) -> dict:
        return {"type": "skipped", "text": self.text, "error": self.error, "line": self.line}


@dataclass(frozen=True)
class SpeechStatus:
    state: str  # "idle" | "speaking"
    waiting: int  # lines queued behind the one being spoken
    speed: float

    def to_dict(self) -> dict:
        return {"type": "speech", "state": self.state, "waiting": self.waiting, "speed": self.speed}


@dataclass(frozen=True)
class CaptionEvent:
    """Speech shown as it is heard, without translation: ``final`` once the line is complete."""

    text: str
    final: bool

    def to_dict(self) -> dict:
        return {"type": "caption", "text": self.text, "final": self.final}


@dataclass(frozen=True)
class LineEvent:
    """A line of English has arrived; its translation and audio follow under the same number."""

    line: int
    english: str

    def to_dict(self) -> dict:
        return {"type": "line", "line": self.line, "english": self.english}


@dataclass(frozen=True)
class AudioEvent:
    """The voice of a line is made."""

    line: int

    def to_dict(self) -> dict:
        return {"type": "audio", "line": self.line}


@dataclass(frozen=True)
class HearingEvent:
    """The words heard so far of a sentence that is not finished; "" once there are none."""

    text: str

    def to_dict(self) -> dict:
        return {"type": "hearing", "text": self.text}
