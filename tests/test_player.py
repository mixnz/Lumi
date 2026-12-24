import sys
import threading
import time
import types

import numpy as np

from lumi.speech.player import TAIL_SECONDS, SoundDevicePlayer, with_tail


def test_silence_follows_the_audio_so_the_end_is_not_cut_off():
    audio = np.full(100, 0.5, dtype=np.float32)
    out = with_tail(audio, 1000)
    tail = int(TAIL_SECONDS * 1000)
    assert len(out) == 100 + tail and out.dtype == np.float32
    assert np.array_equal(out[:100], audio) and not out[100:].any()


def test_a_second_line_waits_until_the_first_has_been_played(monkeypatch):
    """Two speech queues overlap for a moment when the engine is switched."""
    log = []

    def play(audio, rate):
        log.append("play")

    def wait():
        time.sleep(0.05)
        log.append("done")

    monkeypatch.setitem(sys.modules, "sounddevice", types.SimpleNamespace(play=play, wait=wait))
    player = SoundDevicePlayer()
    threads = [threading.Thread(target=player.play, args=(np.zeros(10, dtype=np.float32), 1000)) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(3)
    assert log == ["play", "done", "play", "done"]
