import sys
import types

import numpy as np

from lumi.player import SoundDevicePlayer


def test_play_blocks_until_the_device_finishes(monkeypatch):
    calls = []
    fake = types.SimpleNamespace(
        play=lambda audio, rate: calls.append(("play", audio.dtype, rate)),
        wait=lambda: calls.append(("wait",)),
    )
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    SoundDevicePlayer().play(np.zeros(5, dtype=np.float64), 24000)
    assert calls == [("play", np.dtype("float32"), 24000), ("wait",)]
