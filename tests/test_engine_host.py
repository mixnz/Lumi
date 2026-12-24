import threading

import pytest

from lumi.speech.engine_host import EngineBusyError, EngineHost


def make(factory):
    log = {"ready": [], "unload": 0, "changes": []}
    host = EngineHost(
        factory,
        on_ready=lambda synth, profile: log["ready"].append((synth, profile)),
        on_unload=lambda: log.__setitem__("unload", log["unload"] + 1),
        on_change=lambda status: log["changes"].append(status["state"]),
    )
    return host, log


def test_starts_with_no_engine():
    host, _ = make(lambda p: object())
    assert host.status() == {"state": "none", "profile": None, "error": None}


def test_load_success_calls_on_ready_and_reports_states():
    synth = object()
    host, log = make(lambda p: synth)
    host.load("cpu")
    host.join()
    assert host.status() == {"state": "ready", "profile": "cpu", "error": None}
    assert log["ready"] == [(synth, "cpu")]
    assert log["changes"] == ["loading", "ready"]


def test_load_failure_is_kept_and_does_not_raise():
    def factory(profile):
        raise RuntimeError("no gpu")

    host, log = make(factory)
    host.load("gpu")
    host.join()
    status = host.status()
    assert status["state"] == "failed" and "no gpu" in status["error"]
    assert log["ready"] == []


def test_loading_twice_at_once_is_rejected():
    gate = threading.Event()
    host, _ = make(lambda p: (gate.wait(5), object())[1])
    host.load("cpu")
    with pytest.raises(EngineBusyError):
        host.load("cpu-light")
    gate.set()
    host.join()


def test_switching_engines_unloads_the_old_one_first():
    host, log = make(lambda p: object())
    host.load("cpu")
    host.join()
    host.load("cpu-light")
    host.join()
    assert log["unload"] == 2 and host.status()["profile"] == "cpu-light"


def test_failing_unload_does_not_leave_the_host_stuck_loading():
    def bad_unload():
        raise RuntimeError("cannot stop speech")

    host = EngineHost(lambda p: object(), on_ready=lambda s, p: None, on_unload=bad_unload)
    host.load("cpu")
    status = host.status()
    assert status["state"] == "failed" and "cannot stop speech" in status["error"]
    host2 = EngineHost(lambda p: object(), on_ready=lambda s, p: None)
    host2.load("cpu")  # a host with a healthy unload can load again
    host2.join()
    assert host2.status()["state"] == "ready"


def test_an_engine_that_cannot_be_put_to_use_is_reported_as_failed():
    def on_ready(synth, profile):
        raise RuntimeError("no voices")

    changes = []
    host = EngineHost(lambda p: object(), on_ready=on_ready, on_change=lambda status: changes.append(status["state"]))
    host.load("cpu")
    host.join()
    status = host.status()
    assert status["state"] == "failed" and "no voices" in status["error"]
    assert changes == ["loading", "failed"]
