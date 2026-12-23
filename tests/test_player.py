import numpy as np

from lumi.player import TAIL_SECONDS, with_tail


def test_silence_follows_the_audio_so_the_end_is_not_cut_off():
    audio = np.full(100, 0.5, dtype=np.float32)
    out = with_tail(audio, 1000)
    tail = int(TAIL_SECONDS * 1000)
    assert len(out) == 100 + tail and out.dtype == np.float32
    assert np.array_equal(out[:100], audio) and not out[100:].any()
