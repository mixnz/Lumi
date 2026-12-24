import numpy as np
import pytest

from lumi.speech import model_pins
from lumi.speech.engine import PROFILES, VieneuSynthesizer, _build_vieneu


class FakeSdk:
    sample_rate = 48000

    def __init__(self):
        self.inferred = []

    def list_preset_voices(self):
        return [("Voice A", "a"), ("Voice B", "b")]

    def infer(self, text, voice):
        self.inferred.append((text, voice))
        return [0.0, 0.1, -0.1]


def test_synthesizer_warms_up_and_returns_float32():
    sdk = FakeSdk()
    synth = VieneuSynthesizer("gpu", builder=lambda profile: sdk)
    assert synth.sample_rate == 48000
    assert sdk.inferred == [("Khởi động.", "a")]  # warm-up call on the first preset
    audio = synth.synthesize("Xin chào", "b")
    assert audio.dtype == np.float32 and audio.shape == (3,)
    assert synth.list_preset_voices() == [("Voice A", "a"), ("Voice B", "b")]


def test_synthesizer_without_presets_fails_clearly():
    sdk = FakeSdk()
    sdk.list_preset_voices = lambda: []
    with pytest.raises(RuntimeError, match="no preset voices"):
        VieneuSynthesizer("gpu", builder=lambda profile: sdk)


def test_unknown_profile_is_rejected_before_loading_anything():
    with pytest.raises(ValueError, match="Unknown engine profile"):
        _build_vieneu("banana")


def test_every_profile_has_a_download_list_and_a_marker():
    for profile in PROFILES:
        assert model_pins.PROFILE_DOWNLOADS[profile]
        assert model_pins._DOWNLOAD_MARKERS[profile]


def test_is_downloaded_uses_the_pinned_revision():
    seen = []

    def is_cached(repo, filename, revision):
        seen.append((repo, revision))
        return True

    assert model_pins.is_downloaded("cpu-light", is_cached=is_cached)
    assert seen == [(model_pins.NANO_REPO, model_pins.PINNED_REVISIONS[model_pins.NANO_REPO])]
    assert not model_pins.is_downloaded("gpu", is_cached=lambda *a: False)
