"""Profiles that read the sound of a window, through the HTTP API with fake audio."""

import numpy as np
import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import Settings
from lumi.listen.base import RATE, Word
from lumi.listen.source import ListenSource
from lumi.ocr.engines import EngineRegistry
from lumi.screen.capture_service import CaptureService
from lumi.screen.grabber import ImageFileGrabber
from lumi.screen.sources import SourceInfo
from lumi.speech.speech_control import SpeechRouter


class Lister:
    def list_sources(self):
        return [SourceInfo("window:42", "window", "Some window", 800, 600)]


class Echo:
    def translate(self, text, recent):
        return "vi: " + text


class Synth:
    sample_rate = 1000

    def list_preset_voices(self):
        return [("V", "v")]

    def synthesize(self, text, voice_key):
        return np.zeros(10, dtype=np.float32)


class Player:
    def play(self, audio, rate):
        pass


class Capture:
    error = ""
    pid = None
    on_block = None

    def start(self, pid, on_block):
        self.pid, self.on_block = pid, on_block

    def stop(self):
        self.on_block = None


class Recognizer:
    def recognize(self, samples):
        return [Word("Hello", 0.0, 0.2), Word("there.", 0.3, 0.5)]


class Detector:
    def is_speech(self, samples):
        return bool(np.any(samples))

    def reset(self):
        pass


@pytest.fixture
def env(tmp_path):
    audio = Capture()
    sources = []

    def listen_factory(submit):
        source = ListenSource(audio, lambda kind: (Recognizer(), Detector()), submit, lambda source_id: 7, check_s=0.05)
        resets = source.reset

        def reset():
            source.resets = getattr(source, "resets", 0) + 1
            resets()

        source.reset = reset
        sources.append(source)
        return source

    screen = CaptureService(ImageFileGrabber({}), Lister(), EngineRegistry({}))
    app = create_app(
        Settings(data_dir=tmp_path), Echo(), lambda p: Synth(), Player(), capture=screen, listen_factory=listen_factory
    )
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        yield client, audio, sources[0]


def use_audio(client, name="Video"):
    profile = client.post("/api/profiles", json={"name": name}).json()
    saved = client.put(f"/api/profiles/{profile['id']}", json={**profile, "input": "audio"})
    assert saved.json()["input"] == "audio"
    assert client.post(f"/api/profiles/{profile['id']}/activate").status_code == 200
    return profile["id"]


def test_post_watch_audio_starts_listening_without_screen_capture(env):
    client, audio, _ = env
    use_audio(client)
    with client.websocket_connect("ws://127.0.0.1/ws") as socket:
        response = client.post("/api/watch", json={"source_id": "window:42"})
        assert response.json() == {"watching": True, "error": None}
        assert audio.pid == 7
        assert client.get("/api/capture").json()["running"] is False
        assert client.get("/api/status").json()["watch"]["watching"] is True
        speech = np.concatenate([np.ones(RATE // 2, np.float32), np.zeros(RATE, np.float32)])
        for start in range(0, speech.size, RATE // 10):
            audio.on_block(speech[start : start + RATE // 10])
        event = socket.receive_json()
        while event["type"] != "subtitle":
            event = socket.receive_json()
    assert (event["source"], event["english"], event["vietnamese"]) == ("audio", "Hello there.", "vi: Hello there.")
    assert client.delete("/api/watch").json()["watching"] is False


def test_a_source_that_cannot_be_heard_is_a_clear_error(env):
    client, _, _ = env
    use_audio(client)
    response = client.post("/api/watch", json={"source_id": "monitor:1"})
    assert response.status_code == 400 and "cửa sổ" in response.json()["detail"]
    assert client.post("/api/watch").status_code == 400


def test_profile_switch_resets_listen_source(env):
    client, audio, source = env
    first = client.get("/api/profiles").json()["active"]
    use_audio(client)
    client.post("/api/watch", json={"source_id": "window:42"})
    before = source.resets
    use_audio(client, "Another")
    assert source.resets > before and source.status()["watching"] is True
    client.post(f"/api/profiles/{first}/activate")  # a screen profile: listening ends
    assert source.status()["watching"] is False and audio.on_block is None


def test_skip_backlog_of_the_profile_limits_the_speech_queue(env, monkeypatch):
    client, _, _ = env
    limits = []
    monkeypatch.setattr(
        SpeechRouter, "max_waiting", property(lambda self: None, lambda self, value: limits.append(value))
    )
    profile = client.post("/api/profiles", json={"name": "Skipping"}).json()
    client.put(f"/api/profiles/{profile['id']}", json={**profile, "skip_backlog": True})
    client.post(f"/api/profiles/{profile['id']}/activate")
    assert limits[-1] == 3
    other = client.post("/api/profiles", json={"name": "Plain"}).json()
    client.post(f"/api/profiles/{other['id']}/activate")
    assert limits[-1] is None


def test_captions_only_profile_publishes_captions_and_no_subtitle(env):
    client, audio, _ = env
    profile_id = use_audio(client)
    profile = client.get(f"/api/profiles/{profile_id}").json()
    client.put(f"/api/profiles/{profile_id}", json={**profile, "captions_only": True})
    with client.websocket_connect("ws://127.0.0.1/ws") as socket:
        client.post("/api/watch", json={"source_id": "window:42"})
        speech = np.concatenate([np.ones(RATE, np.float32), np.zeros(RATE, np.float32)])
        for start in range(0, speech.size, RATE // 10):
            audio.on_block(speech[start : start + RATE // 10])
        seen = []
        while not seen or not seen[-1].get("final"):
            event = socket.receive_json()
            assert event["type"] != "subtitle"
            if event["type"] == "caption":
                seen.append(event)
    assert seen[-1] == {"type": "caption", "text": "Hello there.", "final": True}
    client.delete("/api/watch")


def test_the_profile_chooses_the_recognizer(env):
    client, _, source = env
    profile_id = use_audio(client)
    assert source.recognizer == "parakeet"
    profile = client.get(f"/api/profiles/{profile_id}").json()
    assert client.put(f"/api/profiles/{profile_id}", json={**profile, "recognizer": "whisper-small"}).status_code == 200
    assert source.recognizer == "whisper-small"
    assert client.put(f"/api/profiles/{profile_id}", json={**profile, "recognizer": "other"}).status_code == 400
    assert source.recognizer == "whisper-small"


def test_pairing_with_a_recognition_machine(env, monkeypatch, tmp_path):
    from lumi.routes import listen as routes
    from lumi.speech.remote.remote_speech import RemoteConfig

    client, _, source = env
    monkeypatch.setattr(routes, "pair_with", lambda url, code: RemoteConfig(url, "secret-token", "gpu-box"))
    forgotten = []
    source.forget = lambda: forgotten.append(True)
    assert client.get("/api/listen-server").json() == {"paired": False, "name": "", "url": ""}
    answer = client.post("/api/listen-server/pair", json={"address": "gpu", "code": "123456"})
    assert answer.json() == {"paired": True, "name": "gpu-box", "url": "http://gpu:8766"}
    assert "secret-token" not in answer.text
    assert client.delete("/api/listen-server").json()["paired"] is False
    assert len(forgotten) == 2
    assert client.post("/api/listen-server/pair", json={"address": " ", "code": "1"}).status_code == 400
