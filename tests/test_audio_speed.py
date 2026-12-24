import numpy as np
import pytest

from lumi.speech import audio_speed


def _tone(seconds=1.0, rate=24000):
    t = np.arange(int(seconds * rate)) / rate
    return (0.3 * np.sin(2 * np.pi * 220 * t)).astype(np.float32), rate


def test_speed_one_returns_the_same_audio():
    audio, rate = _tone()
    assert audio_speed.change_speed(audio, rate, 1.0) is audio


@pytest.mark.parametrize("speed", [0.4, 2.5])
def test_out_of_range_speed_raises(speed):
    audio, rate = _tone()
    with pytest.raises(ValueError):
        audio_speed.change_speed(audio, rate, speed)


@pytest.mark.skipif(not audio_speed.is_available(), reason="pedalboard is not installed")
def test_faster_speed_shortens_audio_and_keeps_range():
    audio, rate = _tone(1.0)
    out = audio_speed.change_speed(audio, rate, 1.5)
    assert out.dtype == np.float32 and out.ndim == 1
    assert len(out) == pytest.approx(len(audio) / 1.5, rel=0.1)
    assert np.max(np.abs(out)) <= 1.0


def test_without_pedalboard_audio_is_unchanged(monkeypatch):
    monkeypatch.setattr(audio_speed, "is_available", lambda: False)
    audio, rate = _tone()
    assert audio_speed.change_speed(audio, rate, 1.4) is audio
