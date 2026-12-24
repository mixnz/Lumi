import threading
import time

import numpy as np
import pytest

from lumi.speech.speech_control import SpeechRouter
from lumi.speech.speech_queue import SpeechQueue, speed_for_waiting


def wait_until(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return False


class FakeSynth:
    sample_rate = 1000

    def __init__(self, fail_on=()):
        self.calls = []
        self.fail_on = set(fail_on)
        self.lock = threading.Lock()

    def synthesize(self, text, voice_key):
        with self.lock:
            self.calls.append(text)
        if text in self.fail_on:
            raise RuntimeError("synthesis failed")
        return np.full(10, 0.1, dtype=np.float32)


class FakePlayer:
    """Records start/end of each playback; ``hold`` keeps a line "playing" until released."""

    def __init__(self, hold=()):
        self.events = []
        self.gates = {text: threading.Event() for text in hold}
        self.texts = {}

    def bind(self, synth_audio_to_text):
        self.texts = synth_audio_to_text

    def play(self, audio, sample_rate):
        text = f"line{int(round(float(audio[0]) * 1000))}"
        self.events.append(("start", text))
        gate = self.gates.get(text)
        if gate is not None:
            gate.wait(5)
        self.events.append(("end", text))


class TaggedSynth(FakeSynth):
    """Returns audio whose first sample encodes the line number ("line3" -> 0.003)."""

    def synthesize(self, text, voice_key):
        with self.lock:
            self.calls.append(text)
        if text in self.fail_on:
            raise RuntimeError("synthesis failed")
        number = int(text.removeprefix("line"))
        return np.full(10, number / 1000, dtype=np.float32)


def make_queue(synth=None, player=None, step=0.1, cap=1.5):
    synth = synth or TaggedSynth()
    player = player or FakePlayer()
    speeds = []

    def stretch(audio, rate, speed):
        speeds.append(speed)
        return audio

    statuses, skipped = [], []
    q = SpeechQueue(
        synth,
        player,
        voice_key="v",
        speed_step=step,
        speed_cap=cap,
        stretch=stretch,
        on_status=statuses.append,
        on_skipped=lambda text, error: skipped.append((text, error)),
    )
    q.start()
    return q, synth, player, speeds, statuses, skipped


@pytest.mark.parametrize(
    "waiting, expected",
    [(0, 1.0), (1, 1.0), (2, 1.1), (3, 1.2), (5, 1.4), (6, 1.5), (50, 1.5)],
)
def test_speed_for_waiting(waiting, expected):
    assert speed_for_waiting(waiting, step=0.1, cap=1.5) == pytest.approx(expected)


def test_lines_play_in_order():
    q, synth, player, *_ = make_queue()
    for n in (1, 2, 3):
        q.enqueue(f"line{n}")
    assert wait_until(lambda: [e for e in player.events if e[0] == "end"] == [("end", f"line{n}") for n in (1, 2, 3)])
    q.stop()


def test_a_playing_line_is_never_interrupted():
    player = FakePlayer(hold=["line1"])
    q, *_ = make_queue(player=player)
    q.enqueue("line1")
    assert wait_until(lambda: ("start", "line1") in player.events)
    q.enqueue("line2")
    time.sleep(0.1)
    assert ("end", "line1") not in player.events and ("start", "line2") not in player.events
    player.gates["line1"].set()
    assert wait_until(lambda: ("end", "line2") in player.events)
    assert player.events == [("start", "line1"), ("end", "line1"), ("start", "line2"), ("end", "line2")]
    q.stop()


def test_speed_rises_with_the_number_of_waiting_lines():
    player = FakePlayer(hold=["line1"])
    q, synth, player, speeds, *_ = make_queue(player=player)
    q.enqueue("line1")
    assert wait_until(lambda: ("start", "line1") in player.events)
    for n in (2, 3, 4, 5):
        q.enqueue(f"line{n}")
    player.gates["line1"].set()
    assert wait_until(lambda: ("end", "line5") in player.events)
    # line1 started alone (1.0, no stretch); then 3, 2, 1, 0 lines were waiting behind line2..5
    assert speeds == [pytest.approx(1.2), pytest.approx(1.1)]  # only speeds above 1.0 are stretched
    q.stop()


def test_speed_never_exceeds_the_cap():
    player = FakePlayer(hold=["line1"])
    q, synth, player, speeds, *_ = make_queue(player=player, step=0.5, cap=1.3)
    q.enqueue("line1")
    assert wait_until(lambda: ("start", "line1") in player.events)
    for n in range(2, 8):
        q.enqueue(f"line{n}")
    player.gates["line1"].set()
    assert wait_until(lambda: ("end", "line7") in player.events)
    assert speeds and max(speeds) == pytest.approx(1.3)
    q.stop()


def test_next_line_is_synthesized_while_the_current_one_plays():
    player = FakePlayer(hold=["line1"])
    q, synth, player, *_ = make_queue(player=player)
    q.enqueue("line1")
    q.enqueue("line2")
    assert wait_until(lambda: ("start", "line1") in player.events)
    assert wait_until(lambda: "line2" in synth.calls)  # synthesized before line1 finished
    assert ("end", "line1") not in player.events
    player.gates["line1"].set()
    q.stop()


def test_failed_synthesis_is_reported_and_the_queue_continues():
    synth = TaggedSynth(fail_on={"line2"})
    q, synth, player, speeds, statuses, skipped = make_queue(synth=synth)
    for n in (1, 2, 3):
        q.enqueue(f"line{n}")
    assert wait_until(lambda: ("end", "line3") in player.events)
    assert [s[0] for s in skipped] == ["line2"]
    assert "synthesis failed" in skipped[0][1]
    assert ("start", "line2") not in player.events
    q.stop()


def test_status_goes_speaking_then_idle():
    q, synth, player, speeds, statuses, skipped = make_queue()
    q.enqueue("line1")
    assert wait_until(lambda: statuses and statuses[-1].state == "idle")
    assert statuses[0].state == "speaking" and statuses[0].waiting == 0
    q.stop()


def test_stop_ends_the_worker_threads():
    q, *_ = make_queue()
    q.stop()
    assert not any(t.name.startswith("lumi-speech") and t.is_alive() for t in threading.enumerate())


class RecordingDucker:
    def __init__(self, log):
        self.log = log

    def engage(self):
        self.log.append("engage")

    def release(self):
        self.log.append("release")


def test_other_programs_are_lowered_while_lines_play_and_released_when_the_queue_is_empty():
    log = []
    player = FakePlayer()
    original_play = player.play
    player.play = lambda audio, rate: (log.append("play"), original_play(audio, rate))[1]
    q = SpeechQueue(TaggedSynth(), player, "v", 0.1, 1.5, ducker=RecordingDucker(log))
    q.start()
    q.enqueue("line1")
    q.enqueue("line2")
    assert wait_until(lambda: "release" in log)
    q.stop()
    assert log[0] == "engage" and log[-1] == "release"
    assert log.count("release") == 1 and log.count("engage") == log.count("play") == 2


def test_each_line_reports_when_it_starts_with_its_length_and_when_it_ends():
    log = []
    player = FakePlayer()
    q = SpeechQueue(TaggedSynth(), player, "v", 0.1, 1.5, on_line=lambda text, state, seconds: log.append((text, state, seconds)))
    q.start()
    q.enqueue("line1")
    assert wait_until(lambda: len(log) == 2)
    q.stop()
    assert [(t, s) for t, s, _ in log] == [("line1", "started"), ("line1", "finished")]
    assert log[0][2] > 0


def _stop_while_the_first_line_plays(ducker=None):
    player = FakePlayer(hold=["line1"])
    skipped = []
    q = SpeechQueue(TaggedSynth(), player, "v", 0.1, 1.5, on_skipped=lambda text, error: skipped.append(text), ducker=ducker)
    q.start()
    for n in (1, 2, 3, 4):
        q.enqueue(f"line{n}")
    assert wait_until(lambda: ("start", "line1") in player.events)
    stopper = threading.Thread(target=q.stop)
    stopper.start()
    time.sleep(0.05)
    assert stopper.is_alive()  # the line being played is finished first
    player.gates["line1"].set()
    stopper.join(3)
    assert not stopper.is_alive()
    return q, player, skipped


def test_stop_finishes_the_playing_line_and_reports_the_waiting_ones_as_skipped():
    q, player, skipped = _stop_while_the_first_line_plays()
    assert player.events == [("start", "line1"), ("end", "line1")]
    assert sorted(skipped) == ["line2", "line3", "line4"]
    assert q.waiting == 0


def test_stop_with_lines_still_waiting_gives_the_other_programs_their_volume_back():
    log = []
    _stop_while_the_first_line_plays(ducker=RecordingDucker(log))
    assert log[-1] == "release"


def test_clearing_drops_the_waiting_lines_but_finishes_the_playing_one():
    log, skipped, statuses = [], [], []
    player = FakePlayer(hold=["line1"])
    q = SpeechQueue(
        TaggedSynth(), player, "v", 0.1, 1.5,
        on_status=statuses.append, on_skipped=lambda text, error: skipped.append(text), ducker=RecordingDucker(log),
    )
    q.start()
    for n in (1, 2, 3):
        q.enqueue(f"line{n}")
    assert wait_until(lambda: ("start", "line1") in player.events)
    q.clear()
    player.gates["line1"].set()
    assert wait_until(lambda: q.waiting == 0 and log[-1] == "release")
    assert statuses[-1].state == "idle" and skipped == []  # dropped on purpose, nothing failed
    q.enqueue("line4")
    assert wait_until(lambda: ("end", "line4") in player.events)
    q.stop()
    assert [text for kind, text in player.events if kind == "start"] == ["line1", "line4"]


def _queued_before_start(max_waiting, lines=6):
    synth = TaggedSynth()
    skipped = []
    q = SpeechQueue(
        synth, FakePlayer(), voice_key="v", speed_step=0.1, speed_cap=1.5,
        on_skipped=lambda text, error: skipped.append(text),
    )
    q.max_waiting = max_waiting
    for number in range(1, lines + 1):
        q.enqueue(f"line{number}")
    q.start()
    assert wait_until(lambda: q.waiting == 0)
    q.stop()
    return synth.calls, skipped


def test_lines_beyond_max_waiting_are_skipped_oldest_first():
    spoken, skipped = _queued_before_start(3)
    assert skipped == ["line1", "line2", "line3"]
    assert spoken == ["line4", "line5", "line6"]


def test_no_limit_by_default():
    spoken, skipped = _queued_before_start(None)
    assert skipped == [] and len(spoken) == 6


def test_limit_survives_engine_change():
    class Queue:
        max_waiting = None

        def stop(self):
            pass

    router = SpeechRouter(lambda event: None)
    router.max_waiting = 3
    first, second = Queue(), Queue()
    router.attach(first)
    router.detach()
    router.attach(second)
    assert first.max_waiting == second.max_waiting == 3
    router.max_waiting = None
    assert second.max_waiting is None

