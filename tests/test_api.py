import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import Settings
from lumi.translator import TranslationError


class FakeTranslator:
    def __init__(self):
        self.fail = False

    def translate(self, text, glossary, recent):
        if self.fail:
            raise TranslationError("translator down")
        return f"VI({text})"


class FakeSynth:
    sample_rate = 1000

    def list_preset_voices(self):
        return [("Voice", "v1")]

    def synthesize(self, text, voice_key):
        return np.full(10, 0.1, dtype=np.float32)


class FakePlayer:
    def __init__(self):
        self.played = 0

    def play(self, audio, sample_rate):
        self.played += 1


def wait_until(predicate, timeout=3.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def env(tmp_path):
    settings = Settings(data_dir=tmp_path, translator_model="m")
    translator, player = FakeTranslator(), FakePlayer()
    app = create_app(settings, translator, lambda profile: FakeSynth(), player)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        yield client, translator, player


def read_until(ws, predicate, limit=20):
    for _ in range(limit):
        event = ws.receive_json()
        if predicate(event):
            return event
    raise AssertionError("expected event not received")


def test_index_page_is_served(env):
    client, *_ = env
    response = client.get("/")
    assert response.status_code == 200 and "Lumi" in response.text
    assert client.get("/static/app.css").status_code == 200


def test_status_reports_engine_and_translator(env):
    client, *_ = env
    status = client.get("/api/status").json()
    assert status["engine"]["state"] == "none"
    assert status["profiles"] == ["gpu", "cpu", "cpu-light"]
    assert status["translator"]["configured"] is True


@pytest.mark.parametrize("body", [{"text": "   "}, {"text": "x" * 2001}, {}])
def test_bad_text_is_rejected(env, body):
    client, *_ = env
    assert client.post("/api/text", json=body).status_code in (400, 422)


def test_text_without_engine_shows_subtitle_and_reports_skip(env):
    client, *_ = env
    with client.websocket_connect("ws://127.0.0.1/ws") as ws:
        assert ws.receive_json()["type"] == "engine"
        assert client.post("/api/text", json={"text": "Hello."}).status_code == 202
        subtitle = read_until(ws, lambda e: e["type"] == "subtitle")
        assert subtitle["vietnamese"] == "VI(Hello.)" and subtitle["spoken"] is True
        skipped = read_until(ws, lambda e: e["type"] == "skipped")
        assert skipped["text"] == "VI(Hello.)" and "not ready" in skipped["error"]


def test_translator_failure_is_published_as_error_subtitle(env):
    client, translator, _ = env
    translator.fail = True
    with client.websocket_connect("ws://127.0.0.1/ws") as ws:
        ws.receive_json()
        client.post("/api/text", json={"text": "Hello."})
        event = read_until(ws, lambda e: e["type"] == "subtitle")
        assert event["spoken"] is False and "translator down" in event["error"]


def test_full_flow_loads_engine_then_speaks(env):
    client, _, player = env
    with client.websocket_connect("ws://127.0.0.1/ws") as ws:
        ws.receive_json()
        assert client.post("/api/engine", json={"profile": "cpu-light"}).status_code == 202
        read_until(ws, lambda e: e["type"] == "engine" and e["state"] == "ready")
        client.post("/api/text", json={"text": "Hello."})
        read_until(ws, lambda e: e["type"] == "speech" and e["state"] == "speaking")
        read_until(ws, lambda e: e["type"] == "speech" and e["state"] == "idle")
    assert player.played == 1


def test_unknown_engine_is_rejected(env):
    client, *_ = env
    assert client.post("/api/engine", json={"profile": "banana"}).status_code == 400


def test_glossary_can_be_saved_and_read_and_bad_input_is_rejected(env):
    client, *_ = env
    assert client.get("/api/glossary").json() == {}
    assert client.put("/api/glossary", json={"Term": "Thuật ngữ"}).status_code == 200
    assert client.get("/api/glossary").json() == {"Term": "Thuật ngữ"}
    assert client.put("/api/glossary", json={"Term": ""}).status_code == 400


def test_engine_from_settings_loads_at_startup(tmp_path):
    settings = Settings(data_dir=tmp_path, engine="cpu-light")
    app = create_app(settings, FakeTranslator(), lambda profile: FakeSynth(), FakePlayer())
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        assert wait_until(lambda: client.get("/api/status").json()["engine"]["state"] == "ready")


def test_switching_engine_twice_keeps_speech_working(env):
    client, _, player = env
    with client.websocket_connect("ws://127.0.0.1/ws") as ws:
        ws.receive_json()
        for profile in ("cpu-light", "cpu"):
            assert client.post("/api/engine", json={"profile": profile}).status_code == 202
            read_until(ws, lambda e: e["type"] == "engine" and e["state"] == "ready")
        client.post("/api/text", json={"text": "Hello."})
        read_until(ws, lambda e: e["type"] == "speech" and e["state"] == "idle")
    assert player.played == 1
