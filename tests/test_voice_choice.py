import time

from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import ENGINE_CHOICES, Settings
from lumi.speech.voice_choice import VoiceChoice
from tests.test_api_engines import Synth


class Player:
    def play(self, audio, sample_rate):
        pass


def test_remembers_a_valid_engine_and_ignores_anything_else(tmp_path):
    choice = VoiceChoice(tmp_path / "voice.json", ("cpu", "gpu"))
    assert choice.get() is None
    choice.set("gpu")
    assert VoiceChoice(tmp_path / "voice.json", ("cpu", "gpu")).get() == "gpu"
    choice.set("nope")
    assert choice.get() == "gpu"
    (tmp_path / "voice.json").write_text("{broken", encoding="utf-8")
    assert choice.get() is None


def wait_state(client, state):
    for _ in range(100):
        if client.get("/api/status").json()["engine"]["state"] == state:
            return
        time.sleep(0.05)
    raise AssertionError(state)


def test_the_engine_loaded_last_time_loads_again_at_start(tmp_path):
    settings = Settings(data_dir=tmp_path)
    profile = ENGINE_CHOICES[-1]
    with TestClient(create_app(settings, None, lambda p: Synth(), Player()), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        assert client.get("/api/status").json()["engine"]["state"] == "none"
        assert client.post("/api/engine", json={"profile": profile}).status_code == 202
        wait_state(client, "ready")
    with TestClient(create_app(settings, None, lambda p: Synth(), Player()), base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        wait_state(client, "ready")
        assert client.get("/api/status").json()["engine"]["profile"] == profile
