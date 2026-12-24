"""The speech models: named by a variable, or in the downloaded ``listen`` component."""

import os
from pathlib import Path

from lumi.components import get_manager

from .base import SpeechRecognizer, VoiceDetector

COMPONENT = "listen"
FILES = ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt", "silero_vad.onnx")
WHISPER_COMPONENT = "listen-whisper"
WHISPER_MODELS = {"whisper-base": "base.en", "whisper-small": "small.en"}
WHISPER_FILES = ("config.json", "model.bin", "tokenizer.json", "vocabulary.txt")
NOT_INSTALLED = "Chưa cài thành phần nhận giọng nói (trang Bộ máy, mục Thành phần)."
WHISPER_NOT_INSTALLED = "Chưa cài thành phần faster-whisper (trang Bộ máy, mục Thành phần)."


class ListenUnavailableError(RuntimeError):
    pass


def folder() -> Path | None:
    """The folder holding every model file, else ``None``. ``LUMI_LISTEN_MODELS`` names one directly."""
    named = os.environ.get("LUMI_LISTEN_MODELS")
    manager = get_manager()
    if named:
        found = Path(named)
    else:
        found = manager.files_dir(COMPONENT) if manager is not None else None
    if found is None or not all((found / name).is_file() for name in FILES):
        return None
    if manager is not None:
        manager.activate(COMPONENT)
    return found


def whisper_folder(model: str) -> Path | None:
    """The folder of one Whisper model. ``LUMI_WHISPER_MODELS`` names the folder holding the model folders."""
    named = os.environ.get("LUMI_WHISPER_MODELS")
    manager = get_manager()
    if named:
        found = Path(named) / model
    else:
        root = manager.files_dir(WHISPER_COMPONENT) if manager is not None else None
        found = root / model if root is not None else None
    if found is None or not all((found / name).is_file() for name in WHISPER_FILES):
        return None
    if manager is not None:
        manager.activate(WHISPER_COMPONENT)
    return found


def load_detector() -> VoiceDetector:
    """Only the voice detector, for a recognizer that runs elsewhere."""
    found = folder()
    if found is None:
        raise ListenUnavailableError(NOT_INSTALLED)
    from .vad import SileroDetector

    try:
        return SileroDetector(found / "silero_vad.onnx")
    except ImportError as exc:
        raise ListenUnavailableError(NOT_INSTALLED) from exc


def load(kind: str = "parakeet") -> tuple[SpeechRecognizer, VoiceDetector]:
    """Load one of ``RECOGNIZERS`` and the voice detector; raises ``ListenUnavailableError``."""
    found = folder()
    if found is None:
        raise ListenUnavailableError(NOT_INSTALLED)
    model = WHISPER_MODELS.get(kind)
    whisper = whisper_folder(model) if model else None
    if model and whisper is None:
        raise ListenUnavailableError(WHISPER_NOT_INSTALLED)
    from .recognizer import ParakeetRecognizer
    from .vad import SileroDetector
    from .whisper import WhisperRecognizer

    try:
        recognizer = WhisperRecognizer.load(whisper) if model else ParakeetRecognizer(found)
        return recognizer, SileroDetector(found / "silero_vad.onnx")
    except ImportError as exc:
        raise ListenUnavailableError(WHISPER_NOT_INSTALLED if model else NOT_INSTALLED) from exc
