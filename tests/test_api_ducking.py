from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import Settings
from tests.test_api_engines import Synth


class Player:
    def play(self, audio, sample_rate):
        pass


def make(tmp_path):
    app = create_app(Settings(data_dir=tmp_path), None, lambda profile: Synth(), Player())
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def test_defaults_then_saved_and_remembered(tmp_path):
    client = make(tmp_path)
    assert client.get("/api/ducking").json() == {"enabled": True, "level": 25}
    assert client.put("/api/ducking", json={"enabled": False, "level": 40}).json() == {"enabled": False, "level": 40}
    assert make(tmp_path).get("/api/ducking").json() == {"enabled": False, "level": 40}


def test_a_level_outside_0_to_100_is_refused(tmp_path):
    client = make(tmp_path)
    assert client.put("/api/ducking", json={"enabled": True, "level": 150}).status_code == 400
    assert client.put("/api/ducking", json={"enabled": True, "level": -1}).status_code == 400
