"""Events the pipeline publishes to the UI (sent as JSON over the WebSocket)."""

from dataclasses import dataclass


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

    def to_dict(self) -> dict:
        return {
            "type": "subtitle",
            "english": self.english,
            "vietnamese": self.vietnamese,
            "spoken": self.spoken,
            "error": self.error,
            "source": self.source,
        }


@dataclass(frozen=True)
class SkippedEvent:
    text: str  # the Vietnamese line that could not be spoken
    error: str

    def to_dict(self) -> dict:
        return {"type": "skipped", "text": self.text, "error": self.error}


@dataclass(frozen=True)
class SpeechStatus:
    state: str  # "idle" | "speaking"
    waiting: int  # lines queued behind the one being spoken
    speed: float

    def to_dict(self) -> dict:
        return {"type": "speech", "state": self.state, "waiting": self.waiting, "speed": self.speed}
