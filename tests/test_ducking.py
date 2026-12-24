import pytest

from lumi.speech.ducking import DOWN_SECONDS, HOLD_SECONDS, UP_SECONDS, VolumeDucker


class FakeSession:
    def __init__(self, key, volume):
        self.key, self.volume, self.dead = key, volume, False

    def get(self):
        if self.dead:
            raise RuntimeError("gone")
        return self.volume

    def set(self, volume):
        if self.dead:
            raise RuntimeError("gone")
        self.volume = volume


class FakeBackend:
    def __init__(self, sessions):
        self.found = sessions

    def open(self):
        pass

    def close(self):
        pass

    def sessions(self):
        return [s for s in self.found if not s.dead]


class Clock:
    now = 100.0


def make(sessions, level=0.25, enabled=True, state_path=None):
    clock = Clock()
    backend = FakeBackend(sessions)
    ducker = VolumeDucker(backend, lambda: enabled, lambda: level, state_path, clock=lambda: clock.now)
    return ducker, clock, backend


def run(ducker, clock, seconds, step=0.02):
    for _ in range(round(seconds / step)):
        clock.now += step
        ducker.tick(clock.now)


def test_volume_falls_smoothly_to_the_level_and_comes_back_after_the_hold():
    game = FakeSession("game", 0.8)
    ducker, clock, _ = make([game])
    ducker.engage()
    ducker.tick(clock.now)
    seen = []
    for _ in range(round((DOWN_SECONDS + 0.1) / 0.02)):
        clock.now += 0.02
        ducker.tick(clock.now)
        seen.append(game.volume)
    assert all(a >= b for a, b in zip(seen, seen[1:])), "never rises while falling"
    assert max(abs(a - b) for a, b in zip(seen, seen[1:])) < 0.08, "no jump"
    assert game.volume == pytest.approx(0.8 * 0.25)
    ducker.release()
    run(ducker, clock, HOLD_SECONDS - 0.1)
    assert game.volume == pytest.approx(0.8 * 0.25), "held between lines"
    run(ducker, clock, UP_SECONDS + 0.3)
    assert game.volume == pytest.approx(0.8)


def test_a_new_line_during_the_hold_keeps_the_volume_down():
    game = FakeSession("game", 1.0)
    ducker, clock, _ = make([game])
    ducker.engage()
    run(ducker, clock, 0.5)
    ducker.release()
    run(ducker, clock, 0.3)
    ducker.engage()
    run(ducker, clock, 1.5)
    assert game.volume == pytest.approx(0.25)


def test_a_program_that_starts_playing_meanwhile_is_lowered_and_restored():
    first = FakeSession("a", 1.0)
    ducker, clock, backend = make([first])
    ducker.engage()
    run(ducker, clock, 0.5)
    late = FakeSession("b", 0.6)
    backend.found.append(late)
    run(ducker, clock, 0.6)
    assert late.volume == pytest.approx(0.15)
    ducker.release()
    run(ducker, clock, HOLD_SECONDS + UP_SECONDS + 0.3)
    assert (first.volume, late.volume) == (pytest.approx(1.0), pytest.approx(0.6))


def test_a_volume_the_user_set_meanwhile_becomes_the_new_normal():
    game = FakeSession("game", 1.0)
    ducker, clock, _ = make([game])
    ducker.engage()
    run(ducker, clock, 0.6)
    game.volume = 0.5  # the user drags the slider while it is lowered
    run(ducker, clock, 0.1)
    ducker.release()
    run(ducker, clock, HOLD_SECONDS + UP_SECONDS + 0.3)
    assert game.volume == pytest.approx(0.5)


def test_disabled_does_nothing_and_turning_it_off_restores():
    game = FakeSession("game", 0.7)
    ducker, clock, _ = make([game], enabled=False)
    ducker.engage()
    run(ducker, clock, 0.5)
    assert game.volume == 0.7

    state = {"on": True}
    ducker = VolumeDucker(FakeBackend([game]), lambda: state["on"], lambda: 0.25, clock=lambda: clock.now)
    ducker.engage()
    run(ducker, clock, 0.5)
    assert game.volume < 0.7
    state["on"] = False
    run(ducker, clock, UP_SECONDS + 0.3)
    assert game.volume == pytest.approx(0.7)


def test_a_program_that_closes_is_forgotten_without_error():
    game, other = FakeSession("game", 1.0), FakeSession("other", 1.0)
    ducker, clock, _ = make([game, other])
    ducker.engage()
    run(ducker, clock, 0.4)
    game.dead = True
    run(ducker, clock, 0.4)
    assert other.volume == pytest.approx(0.25)


def test_a_crashed_run_is_repaired_from_the_saved_state(tmp_path):
    state = tmp_path / "ducking_state.json"
    game = FakeSession("game", 0.9)
    ducker, clock, _ = make([game], state_path=state)
    ducker.engage()
    run(ducker, clock, 0.5)
    assert state.is_file() and game.volume < 0.9
    # the app dies here; the next start finds the program still lowered
    again, _, _ = make([game], state_path=state)
    again.recover()
    assert game.volume == pytest.approx(0.9) and not state.exists()


def test_the_state_file_is_removed_after_a_normal_restore(tmp_path):
    state = tmp_path / "ducking_state.json"
    game = FakeSession("game", 0.9)
    ducker, clock, _ = make([game], state_path=state)
    ducker.engage()
    run(ducker, clock, 0.5)
    ducker.release()
    run(ducker, clock, HOLD_SECONDS + UP_SECONDS + 0.3)
    assert not state.exists() and not ducker.busy()
