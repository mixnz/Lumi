"""The speech models: named by a variable, or in the downloaded ``listen`` component."""

import os
from pathlib import Path

from lumi.components import get_manager

from .base import SpeechRecognizer, VoiceDetector

COMPONENT = "listen"
FILES = ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx", "tokens.txt", "silero_vad.onnx")
NOT_INSTALLED = "Chưa cài thành phần nhận giọng nói (trang Bộ máy, mục Thành phần)."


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


def load() -> tuple[SpeechRecognizer, VoiceDetector]:
    """Load both models (a few seconds); raises ``ListenUnavailableError``."""
    found = folder()
    if found is None:
        raise ListenUnavailableError(NOT_INSTALLED)
    from .recognizer import ParakeetRecognizer
    from .vad import SileroDetector

    try:
        return ParakeetRecognizer(found), SileroDetector(found / "silero_vad.onnx")
    except ImportError as exc:
        raise ListenUnavailableError(NOT_INSTALLED) from exc
