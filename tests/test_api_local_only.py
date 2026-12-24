import numpy as np
import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import ConfigError, Settings
from lumi.screen.grabber import ImageFileGrabber
from lumi.screen.capture_service import CaptureService
from lumi.ocr.engines import EngineRegistry


class Lister:
    def list_sources(self):
        return []


class Translator:
    def translate(self, text, recent):
        return text


class Synth:
    sample_rate = 1000

    def list_preset_voices(self):
        return [("V", "v")]

    def synthesize(self, text, voice_key):
        return np.zeros(10, dtype=np.float32)


class Player:
    def play(self, audio, rate):
        pass


def make_client(tmp_path, client_host, allow_remote=False):
    service = CaptureService(ImageFileGrabber({}), Lister(), EngineRegistry({}, {}))
    settings = Settings(data_dir=tmp_path, allow_remote_control=allow_remote)
    app = create_app(settings, Translator(), lambda p: Synth(), Player(), capture=service)
    return TestClient(app, base_url="http://127.0.0.1", client=(client_host, 50000))


GUARDED = [
    ("get", "/api/sources"),
    ("get", "/api/capture"),
    ("post", "/api/capture"),
    ("post", "/api/capture/snapshot"),
    ("delete", "/api/capture"),
    ("get", "/api/capture/preview"),
    ("post", "/api/engines/entries"),
    ("put", "/api/engines/entries/x"),
    ("delete", "/api/engines/entries/x"),
    ("post", "/api/engines/entries/x/test"),
    ("get", "/api/cache"),
    ("delete", "/api/cache"),
    ("get", "/api/ducking"),
    ("put", "/api/ducking"),
    ("get", "/api/developer"),
    ("put", "/api/developer"),
    ("get", "/api/hotkeys"),
    ("put", "/api/hotkeys"),
    ("get", "/api/overlay"),
    ("put", "/api/overlay"),
    ("get", "/api/local-llm"),
    ("post", "/api/local-llm/x"),
    ("delete", "/api/local-llm/x"),
    ("get", "/api/regions"),
    ("put", "/api/regions"),
    ("post", "/api/ocr-test"),
    ("post", "/api/engine"),
    ("post", "/api/profiles"),
    ("put", "/api/profiles/abcd1234"),
    ("post", "/api/profiles/abcd1234/activate"),
    ("delete", "/api/profiles/abcd1234"),
    ("get", "/api/watch"),
    ("post", "/api/watch"),
    ("delete", "/api/watch"),
    ("get", "/api/components"),
    ("post", "/api/components/ocr/install"),
    ("delete", "/api/components/ocr"),
]


@pytest.mark.parametrize("method, path", GUARDED)
def test_remote_clients_cannot_use_capture_or_engine_routes(tmp_path, method, path):
    with make_client(tmp_path, "203.0.113.7") as client:
        response = getattr(client, method)(path, **({"json": {}} if method in ("post", "put") else {}))
        assert response.status_code == 403
        assert "computer running Lumi" in response.json()["detail"]


@pytest.mark.parametrize("host", ["127.0.0.1", "::1"])
def test_local_clients_are_allowed(tmp_path, host):
    with make_client(tmp_path, host) as client:
        assert client.get("/api/sources").status_code == 200
        assert client.get("/api/regions").status_code == 200


def test_remote_clients_can_still_use_the_page_and_text_routes(tmp_path):
    with make_client(tmp_path, "203.0.113.7") as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/status").status_code == 200
        assert client.post("/api/text", json={"text": "Hello."}).status_code == 202


def test_the_guard_can_be_switched_off_explicitly(tmp_path):
    with make_client(tmp_path, "203.0.113.7", allow_remote=True) as client:
        assert client.get("/api/sources").status_code == 200


def test_setting_is_read_from_the_environment():
    assert Settings.from_env({}).allow_remote_control is False
    assert Settings.from_env({"LUMI_ALLOW_REMOTE_CONTROL": "1"}).allow_remote_control is True
    assert Settings.from_env({"LUMI_ALLOW_REMOTE_CONTROL": "true"}).allow_remote_control is True
    assert Settings.from_env({"LUMI_ALLOW_REMOTE_CONTROL": "0"}).allow_remote_control is False
    with pytest.raises(ConfigError):
        Settings.from_env({"LUMI_ALLOW_REMOTE_CONTROL": "maybe"})
