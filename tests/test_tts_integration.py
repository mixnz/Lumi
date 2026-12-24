"""Loads the real model (downloads it on first use). Run with: pytest -m slow"""

import os

import pytest

from lumi.speech.engine import VieneuSynthesizer

pytestmark = pytest.mark.slow


def _profile():
    return os.environ.get("LUMI_TEST_ENGINE", "cpu-light")


def test_real_engine_speaks_a_short_line():
    synth = VieneuSynthesizer(_profile())
    voices = synth.list_preset_voices()
    assert voices
    audio = synth.synthesize("Chào bạn, hôm nay trời đẹp.", voices[0][1])
    assert len(audio) > synth.sample_rate * 0.5  # more than half a second of audio
    assert abs(audio).max() > 0.01
