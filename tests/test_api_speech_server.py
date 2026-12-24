import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import Settings
from lumi.speech.remote.remote_speech import RemoteSpeechError, RemoteSynthesizer, pair_with
from lumi.speech.remote.speech_pairing import PairingStore
from lumi.speech.speech_queue import SpeechQueue
from lumi.speech.remote.speech_server import ServerEngine, create_speech_app
from tests.test_api_engines import Player, Synth
from tests.test_speech_server import FakeSynth


def wait_for(predicate, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return False


class Played(Player):
    def __init__(self):
        self.rates = []

    def play(self, audio, rate):
        self.rates.append(rate)


@pytest.fixture
def world(tmp_path):
    """The game PC app plus a speech server it can pair with (no network: both run in this process)."""
    pairing = PairingStore(tmp_path / "server" / "p.json", code_factory=lambda: "123456")
    engine = ServerEngine(lambda profile: FakeSynth(rate=22050), "cpu-light")
    engine.start()
    engine.join(2)
    server = TestClient(create_speech_app(engine, pairing, "Kitchen PC"))
    player = Played()
    built = []

    def local_factory(profile):
        built.append(profile)
        return Synth()

    app = create_app(
        Settings(data_dir=tmp_path / "pc"), None, local_factory, player,
        remote_synth_factory=lambda config: RemoteSynthesizer(config, client=server),
        pair_func=lambda address, code: pair_with(address, code, client=server),
    )
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        yield client, built, player, tmp_path


def test_pairing_is_saved_without_the_token_and_can_be_removed(world):
    client, _, _, tmp_path = world
    assert client.get("/api/speech-server").json() == {"paired": False, "name": None, "url": None, "active": False}
    assert client.post("/api/speech-server/pair", json={"address": "kitchen", "code": "000000"}).status_code == 400
    answer = client.post("/api/speech-server/pair", json={"address": "kitchen", "code": "123456"})
    assert answer.status_code == 200 and answer.json()["paired"] and answer.json()["name"] == "Kitchen PC"
    assert "token" not in answer.text
    assert (tmp_path / "pc" / "speech_remote.json").exists()
    assert not client.delete("/api/speech-server").json()["paired"]
    assert not (tmp_path / "pc" / "speech_remote.json").exists()


def test_the_remote_engine_needs_a_pairing_and_never_loads_a_local_model(world):
    client, built, _, _ = world
    assert client.post("/api/engine", json={"profile": "remote"}).status_code == 202
    assert wait_for(lambda: client.get("/api/status").json()["engine"]["state"] == "failed")
    assert "paired" in client.get("/api/status").json()["engine"]["error"] and built == []


def test_a_paired_server_becomes_the_active_engine_without_loading_a_local_model(world):
    client, built, _, _ = world
    client.post("/api/speech-server/pair", json={"address": "kitchen", "code": "123456"})
    client.post("/api/engine", json={"profile": "remote"})
    assert wait_for(lambda: client.get("/api/status").json()["engine"]["state"] == "ready")
    assert client.get("/api/speech-server").json()["active"] and built == []


def test_removing_the_active_server_shows_no_engine_and_pairing_again_reloads_the_remote_engine(world):
    client, _, _, _ = world
    pair = {"address": "kitchen", "code": "123456"}
    client.post("/api/speech-server/pair", json=pair)
    client.post("/api/engine", json={"profile": "remote"})
    assert wait_for(lambda: client.get("/api/status").json()["engine"]["state"] == "ready")
    client.delete("/api/speech-server")
    engine = client.get("/api/status").json()["engine"]
    assert engine["state"] == "none" and engine["profile"] is None  # not "ready" with nothing attached
    client.post("/api/engine", json={"profile": "remote"})
    assert wait_for(lambda: client.get("/api/status").json()["engine"]["state"] == "failed")  # nothing is paired now
    client.post("/api/speech-server/pair", json=pair)  # the failed remote engine is tried again with the new pairing
    assert wait_for(lambda: client.get("/api/status").json()["engine"]["state"] == "ready")


def test_the_speech_queue_hands_each_line_its_own_sample_rate_to_the_player():
    class Two:
        def __init__(self):
            self.rates, self.index = [22050, 16000], 0

        @property
        def sample_rate(self):
            return self.rates[self.index - 1]  # the rate of the line made last

        def synthesize(self, text, voice_key):
            self.index += 1
            return np.ones(10, dtype=np.float32)

    player = Played()
    queue = SpeechQueue(Two(), player, "v", speed_step=0.1, speed_cap=1.5, on_status=lambda s: None, on_skipped=lambda *a: None)
    queue.start()
    queue.enqueue("one")
    queue.enqueue("two")
    assert wait_for(lambda: len(player.rates) == 2)
    queue.stop()
    assert player.rates == [22050, 16000]


class FakeDiscovery:
    def __init__(self, found=(), fail=False):
        self.found, self.fail = list(found), fail

    def browse(self, seconds=3.0):
        if self.fail:
            raise OSError("no multicast")
        return self.found


def discovery_app(tmp_path, **options):
    app = create_app(Settings(data_dir=tmp_path / "pc"), None, lambda profile: Synth(), Player(), **options)
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def test_found_servers_are_listed_and_a_network_without_multicast_gives_an_empty_list(tmp_path):
    from lumi.speech.remote.speech_discovery import FoundServer

    found = [FoundServer("Kitchen PC", "192.168.1.9:8765", "cpu-light")]
    with discovery_app(tmp_path, discovery=FakeDiscovery(found)) as client:
        assert client.get("/api/speech-server/discover").json() == [
            {"name": "Kitchen PC", "address": "192.168.1.9:8765", "profile": "cpu-light"}
        ]
    with discovery_app(tmp_path, discovery=FakeDiscovery(fail=True)) as client:
        assert client.get("/api/speech-server/discover").json() == []


def test_status_tells_whether_a_server_answers_and_never_shows_the_token(world):
    client, _, _, tmp_path = world
    assert client.get("/api/speech-server/status").status_code == 400  # nothing paired, no address
    client.post("/api/speech-server/pair", json={"address": "kitchen", "code": "123456"})
    answers = {"kitchen": {"name": "Kitchen PC", "profile": "cpu-light", "state": "ready", "error": None}}

    def info(address):
        if address not in answers:
            raise RemoteSpeechError("Cannot reach the speech server: ConnectError")
        return answers[address]

    with discovery_app(tmp_path / "other", info_func=info) as other:
        assert other.get("/api/speech-server/status", params={"address": "kitchen"}).json()["state"] == "ready"
        down = other.get("/api/speech-server/status", params={"address": "gone"}).json()
        assert down == {"reachable": False, "error": "Cannot reach the speech server: ConnectError"}
    assert "token" not in client.get("/api/speech-server/status", params={"address": "x"}).text
