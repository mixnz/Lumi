import wave

import numpy as np
import pytest

from lumi import components
from lumi.listen import model_files
from lumi.listen.base import Word
from lumi.listen.recognizer import words_from_tokens
from lumi.listen.vad import SileroDetector


def test_tokens_become_words():
    words = words_from_tokens([" Take", " this", " k", "ey", "."], [0.1, 0.3, 0.5, 0.6, 0.9])
    assert words == [Word("Take", 0.1, 0.1), Word("this", 0.3, 0.3), Word("key.", 0.5, 0.6)]


class FakeVad:
    """Stands in for sherpa-onnx: speech is detected when the last window holds sound."""

    def __init__(self):
        self.windows, self.detected, self.resets = [], False, 0

    def accept_waveform(self, window):
        self.windows.append(window.size)
        self.detected = bool(np.any(window))

    def is_speech_detected(self):
        return self.detected

    def empty(self):
        return True

    def reset(self):
        self.resets += 1
        self.detected = False


def test_detector_feeds_whole_windows_and_keeps_the_rest():
    vad = FakeVad()
    detector = SileroDetector(vad=vad)
    assert detector.is_speech(np.ones(700, np.float32)) is True
    assert detector.is_speech(np.zeros(100, np.float32)) is True  # less than a window: nothing new
    assert detector.is_speech(np.zeros(1600, np.float32)) is False
    assert set(vad.windows) == {512}
    detector.reset()
    assert vad.resets == 1


def test_missing_component_raises_with_vietnamese_message(monkeypatch, tmp_path):
    monkeypatch.delenv("LUMI_LISTEN_MODELS", raising=False)
    components.configure(components.ComponentManager(tmp_path, []))
    try:
        with pytest.raises(model_files.ListenUnavailableError, match="Chưa cài"):
            model_files.load()
    finally:
        components.configure(None)


def test_manifest_has_the_listen_component():
    spec = {s.id: s for s in components.load_manifest()}["listen"]
    wheels = sorted(p.name.split("-")[0] for p in spec.parts if p.kind == "wheel")
    assert wheels == ["sherpa_onnx", "sherpa_onnx_core"]
    assert {p.target for p in spec.parts if p.kind == "file"} == set(model_files.FILES)
    assert all(len(p.sha256) == 64 and p.size > 0 for p in spec.parts)


def test_whisper_needs_its_own_component(monkeypatch, tmp_path):
    listen = tmp_path / "listen"
    listen.mkdir()
    for name in model_files.FILES:
        (listen / name).write_bytes(b"x")
    monkeypatch.setenv("LUMI_LISTEN_MODELS", str(listen))
    monkeypatch.delenv("LUMI_WHISPER_MODELS", raising=False)
    components.configure(components.ComponentManager(tmp_path / "components", []))
    try:
        with pytest.raises(model_files.ListenUnavailableError, match="faster-whisper"):
            model_files.load("whisper-base")
    finally:
        components.configure(None)


def test_manifest_has_the_whisper_component():
    spec = {s.id: s for s in components.load_manifest()}["listen-whisper"]
    assert spec.requires == ("listen",)
    wheels = {p.name.split("-")[0] for p in spec.parts if p.kind == "wheel"}
    assert {"faster_whisper", "ctranslate2", "av", "tokenizers", "huggingface_hub"} <= wheels
    assert not {"onnxruntime", "numpy"} & wheels  # not needed, and already in the program
    targets = {p.target for p in spec.parts if p.kind == "file"}
    assert targets == {f"{m}/{f}" for m in model_files.WHISPER_MODELS.values() for f in model_files.WHISPER_FILES}
    assert all(len(p.sha256) == 64 and p.size > 0 for p in spec.parts)


@pytest.mark.slow
def test_real_model_reads_a_sentence():
    folder = model_files.folder()
    if folder is None or not (folder / "test.wav").is_file():
        pytest.skip("set LUMI_LISTEN_MODELS to a folder with the models and a test.wav")
    with wave.open(str(folder / "test.wav")) as source:
        samples = np.frombuffer(source.readframes(source.getnframes()), np.int16).astype(np.float32) / 32768
    recognizer, detector = model_files.load()
    assert "portrait" in " ".join(word.text for word in recognizer.recognize(samples))
    assert any(detector.is_speech(samples[i : i + 1600]) for i in range(0, samples.size, 1600))
