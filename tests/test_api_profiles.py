import threading
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from lumi.api import create_app
from lumi.screen.grabber import ImageFileGrabber
from lumi.screen.sources import SourceInfo
from lumi.screen.capture_service import CaptureService
from lumi.config import ConfigError, Settings
from lumi.ocr.engines import EngineRegistry


class Echo:
    """Translates "Ask" and keeps whatever is inside <keep> tags, like a good model."""

    def __init__(self):
        self.texts = []

    def translate(self, text, recent):
        self.texts.append(text)
        return text.replace("Ask", "Hỏi")


class Lister:
    def list_sources(self):
        return [SourceInfo("monitor:1", "monitor", "Screen", 100, 100)]


class Engine:
    name = "windows"

    def __init__(self):
        self.text = "Ask Lumi now."

    def recognize(self, rgb):
        return self.text


class Synth:
    sample_rate = 1000

    def list_preset_voices(self):
        return [("V", "v")]

    def synthesize(self, text, voice_key):
        return np.zeros(10, dtype=np.float32)


class Player:
    def play(self, audio, rate):
        pass


def wait_until(predicate, timeout=3.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if predicate():
            return True
        time.sleep(0.02)
    return False


@pytest.fixture
def env(tmp_path):
    image = tmp_path / "s.png"
    Image.fromarray(np.full((200, 400, 3), 120, np.uint8)).save(image)
    engine, translator, built = Engine(), Echo(), []
    registry = EngineRegistry({"windows": lambda language="en": engine, "vietocr": lambda language="en": engine}, availability={"windows": lambda: True})
    service = CaptureService(ImageFileGrabber({"monitor:1": image}), Lister(), registry)

    def factory(provider, model):
        built.append((provider, model))
        if provider == "deepseek":
            raise ConfigError("Provider 'deepseek' needs an API key: set LUMI_DEEPSEEK_API_KEY.")
        return Echo()

    app = create_app(
        Settings(data_dir=tmp_path), translator, lambda p: Synth(), Player(), capture=service, translator_factory=factory
    )
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        yield client, translator, engine, built


def subtitles(client, count, action):
    """Collect ``count`` subtitle events produced while ``action`` runs."""
    found = []
    with client.websocket_connect("ws://127.0.0.1/ws") as ws:
        action()
        while len(found) < count:
            event = ws.receive_json()
            if event["type"] == "subtitle":
                found.append(event)
    return found


def test_a_default_profile_exists_and_is_active(env):
    client, *_ = env
    data = client.get("/api/profiles").json()
    assert [p["name"] for p in data["profiles"]] == ["Default"] and data["active"] == data["profiles"][0]["id"]
    assert client.get("/api/status").json()["profile"]["name"] == "Default"


def change_active(client, **changes):
    """Save the active profile with ``changes``, as the page does."""
    profile = client.get("/api/profile").json()
    return client.put(f"/api/profiles/{profile['id']}", json={**profile, **changes})


def words(client):
    profile = client.get("/api/profile").json()
    return profile["glossary"], profile["never_translate"]


def test_profiles_keep_separate_settings(env):
    client, *_ = env
    default_id = client.get("/api/profiles").json()["active"]
    assert change_active(client, glossary={"Old Bridge": "Cầu Cũ"}, never_translate=["Lumi"]).status_code == 200
    other = client.post("/api/profiles", json={"name": "Other"}).json()
    assert other["glossary"] == {} and other["never_translate"] == []
    assert client.post(f"/api/profiles/{other['id']}/activate").status_code == 200
    assert words(client) == ({}, [])
    client.post(f"/api/profiles/{default_id}/activate")
    assert words(client) == ({"Old Bridge": "Cầu Cũ"}, ["Lumi"])


def test_a_copied_profile_starts_with_the_same_settings(env):
    client, *_ = env
    change_active(client, never_translate=["Lumi"])
    default_id = client.get("/api/profiles").json()["active"]
    copy = client.post("/api/profiles", json={"name": "Copy", "copy_from": default_id}).json()
    assert copy["never_translate"] == ["Lumi"]


def test_never_translate_and_glossary_hold_through_the_whole_pipeline(env):
    client, translator, *_ = env
    change_active(client, never_translate=["Lumi"], glossary={"now": "ngay"})
    (event,) = subtitles(client, 1, lambda: client.post("/api/text", json={"text": "Ask Lumi now."}))
    assert event["vietnamese"] == "Hỏi Lumi ngay."
    assert translator.texts == ["Ask <keep>Lumi</keep> <keep>ngay</keep>."]


def test_bad_input_is_a_400_and_unknown_profile_a_404(env):
    client, *_ = env
    assert change_active(client, never_translate="Lumi").status_code == 400
    assert change_active(client, glossary={"a": ""}).status_code == 400
    assert client.post("/api/profiles", json={"name": "  "}).status_code == 400
    assert client.post("/api/profiles", json={"name": "default"}).status_code == 400  # duplicate
    assert client.get("/api/profiles/deadbeef").status_code == 404
    assert client.post("/api/profiles/deadbeef/activate").status_code == 404


def test_the_last_profile_cannot_be_deleted_but_others_can(env):
    client, *_ = env
    default_id = client.get("/api/profiles").json()["active"]
    assert client.delete(f"/api/profiles/{default_id}").status_code == 400
    other = client.post("/api/profiles", json={"name": "Other"}).json()
    assert client.delete(f"/api/profiles/{other['id']}").status_code == 200
    assert len(client.get("/api/profiles").json()["profiles"]) == 1


def test_a_profile_translator_is_built_and_a_missing_key_is_rejected_without_saving(env):
    client, _, _, built = env
    active = client.get("/api/profile").json()
    ok = {**active, "translator_provider": "gemini", "translator_model": "m"}
    assert client.put(f"/api/profiles/{active['id']}", json=ok).status_code == 200
    assert built == [("gemini", "m")]
    bad = {**active, "translator_provider": "deepseek"}
    response = client.put(f"/api/profiles/{active['id']}", json=bad)
    assert response.status_code == 400 and "LUMI_DEEPSEEK_API_KEY" in response.json()["detail"]
    assert client.get("/api/profile").json()["translator_provider"] == "gemini"


def test_regions_belong_to_the_profile(env):
    client, *_ = env
    region = {"name": "Sub", "x": 0.1, "y": 0.1, "w": 0.5, "h": 0.2, "action": "speak", "engine": "windows"}
    assert client.put("/api/regions", json=[region]).status_code == 200
    other = client.post("/api/profiles", json={"name": "Other"}).json()
    client.post(f"/api/profiles/{other['id']}/activate")
    assert client.get("/api/regions").json() == []


def test_watching_reads_the_screen_and_translates_new_lines_once(env):
    client, translator, engine, _ = env
    region = {"name": "Sub", "x": 0.1, "y": 0.1, "w": 0.5, "h": 0.2, "action": "subtitle", "engine": "windows"}
    change_active(client, never_translate=["Lumi"])
    client.put("/api/regions", json=[region])
    active = client.get("/api/profile").json()
    client.put(f"/api/profiles/{active['id']}", json={**active, "poll_ms": 100, "stable_ms": 100})
    client.post("/api/capture", json={"source_id": "monitor:1"})

    def start():
        assert client.post("/api/watch").json()["watching"] is True

    (event,) = subtitles(client, 1, start)
    assert event["source"] == "Sub" and event["vietnamese"] == "Hỏi Lumi now." and event["spoken"] is False
    time.sleep(0.5)  # the same text on screen must not be translated again
    assert len(translator.texts) == 1
    assert client.delete("/api/watch").json()["watching"] is False


def test_a_vietnamese_profile_is_read_without_translating(env):
    client, translator, engine, _ = env
    assert [l["code"] for l in client.get("/api/profiles").json()["languages"]] == ["en", "vi"]
    region = {"name": "Sub", "x": 0.1, "y": 0.1, "w": 0.5, "h": 0.2, "action": "subtitle", "engine": "windows"}
    client.put("/api/regions", json=[region])
    active = client.get("/api/profile").json()
    saved = client.put(f"/api/profiles/{active['id']}", json={**active, "source_language": "vi", "poll_ms": 100, "stable_ms": 100})
    assert saved.json()["source_language"] == "vi"
    client.post("/api/capture", json={"source_id": "monitor:1"})
    (event,) = subtitles(client, 1, lambda: client.post("/api/watch"))
    assert event["vietnamese"] == event["english"] and not translator.texts


def test_switching_profiles_drops_the_lines_still_waiting_from_the_old_one(env):
    client, translator, *_ = env
    started, release = threading.Event(), threading.Event()
    translate = translator.translate

    def slow(text, recent):
        if text == "Ask one.":
            started.set()
            release.wait(3)
        return translate(text, recent)

    translator.translate = slow
    first = client.get("/api/profiles").json()["active"]
    other = client.post("/api/profiles", json={"name": "Other"}).json()["id"]

    def action():
        client.post("/api/text", json={"text": "Ask one."})
        client.post("/api/text", json={"text": "Ask two."})
        assert started.wait(3)
        client.post(f"/api/profiles/{first}/activate")  # already active: nothing is dropped
        client.post(f"/api/profiles/{other}/activate")
        release.set()
        client.post("/api/text", json={"text": "Ask three."})

    assert [e["english"] for e in subtitles(client, 1, action)] == ["Ask three."]
    assert "Ask two." not in translator.texts
