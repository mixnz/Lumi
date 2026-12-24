"""VieNeu-TTS engine profiles and the synthesizer built on the SDK.

Profiles: ``gpu`` (NVIDIA, PyTorch), ``cpu`` (ONNX, full quality) and ``cpu-light`` (ONNX,
Nano model, lower quality). Models are loaded from the revisions pinned in ``model_pins``.
"""

import os
import threading
from pathlib import Path

import numpy as np

from lumi.speech.model_pins import resolve_model_paths

PROFILES: tuple[str, ...] = ("gpu", "cpu", "cpu-light")


def _build_vieneu(profile: str):
    """Create the SDK object for an engine profile from the pinned local snapshots."""
    if profile not in PROFILES:
        raise ValueError(f"Unknown engine profile {profile!r}.")
    from vieneu import Vieneu  # imported here so the rest of the package needs no model

    paths = resolve_model_paths(profile)
    if profile == "gpu":
        # The SDK runs repo code from a local tokenizer path only with this flag. The
        # snapshot is pinned (model_pins.py), so the code is the reviewed revision.
        os.environ.setdefault("VIENEU_TRUST_REMOTE_CODE", "1")
        return Vieneu(backbone_repo=paths.main, moss_tokenizer=paths.extra)
    if profile == "cpu":
        graphs = str(Path(paths.main) / "onnx_update")
        return Vieneu(
            backbone_repo=paths.main,
            backend="onnx",
            onnx_subfolder="onnx_update",
            onnx_dir=graphs,
            codec_dir=paths.extra,
        )
    return Vieneu(mode="v3nano", onnx_dir=paths.main)


class VieneuSynthesizer:
    """VieNeu-TTS for one engine profile. One lock guards every engine call."""

    def __init__(self, profile: str, builder=_build_vieneu) -> None:
        self._tts = builder(profile)
        self._lock = threading.Lock()
        self.sample_rate = int(self._tts.sample_rate)
        voices = self.list_preset_voices()
        if not voices:
            raise RuntimeError("The speech engine has no preset voices.")
        self.synthesize("Khởi động.", voices[0][1])  # the first call is slow (GPU warm-up)

    def list_preset_voices(self) -> list[tuple[str, str]]:
        """Return ``(label, sdk_name)`` for the built-in voices."""
        with self._lock:
            return list(self._tts.list_preset_voices())

    def synthesize(self, text: str, voice_key: str) -> np.ndarray:
        """Return mono float32 audio at ``sample_rate``; raise on failure or unknown voice."""
        with self._lock:
            audio = self._tts.infer(text, voice=voice_key)
        return np.asarray(audio, dtype=np.float32)
