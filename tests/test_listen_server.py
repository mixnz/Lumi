import numpy as np
import pytest
from fastapi.testclient import TestClient

from lumi.listen.base import RATE, Word
from lumi.listen.model_files import ListenUnavailableError
from lumi.listen.remote import RemoteRecognizer, loader
from lumi.listen.server import create_listen_app
from lumi.speech.remote.remote_speech import RemoteConfig, RemoteConfigStore, RemoteSpeechError, pair_with
from lumi.speech.remote.speech_pairing import PairingStore
from lumi.speech.remote.speech_server import ServerEngine


class Recognizer:
    def __init__(self):
        self.heard = []

    def recognize(self, samples):
        self.heard.append(samples)
        return [Word("Hello", 0.0, 0.2), Word("there.", 0.3, 0.5)]


def server(tmp_path, recognizer=None, start=True):
    recognizer = recognizer or Recognizer()
    engine = ServerEngine(lambda model: recognizer, "small.en")
    if start:
        engine.start()
        engine.join()
    pairing = PairingStore(tmp_path / "server.json", code_factory=lambda: "123456")
    return TestClient(create_listen_app(engine, pairing, "gpu-box")), recognizer


def paired(tmp_path):
    client, recognizer = server(tmp_path)
    token = client.post("/pair", json={"code": "123456"}).json()["token"]
    return client, recognizer, RemoteConfig("http://gpu:8766", token, "gpu-box")


def test_info_is_open_and_names_the_model(tmp_path):
    client, _ = server(tmp_path)
    info = client.get("/info").json()
    assert (info["name"], info["model"], info["state"]) == ("gpu-box", "small.en", "ready")


def test_recognizing_needs_a_token(tmp_path):
    client, _ = server(tmp_path)
    assert client.post("/recognize", content=b"\0\0").status_code == 401


def test_the_client_gets_the_words_back(tmp_path):
    client, recognizer, config = paired(tmp_path)
    words = RemoteRecognizer(config, client=client).recognize(np.full(RATE, 0.5, np.float32))
    assert words == [Word("Hello", 0.0, 0.2), Word("there.", 0.3, 0.5)]
    assert recognizer.heard[0].dtype == np.float32
    assert recognizer.heard[0].size == RATE
    assert recognizer.heard[0][0] == pytest.approx(0.5, abs=1e-3)


@pytest.mark.parametrize("body", [b"", b"\0", b"\0\0" * (RATE * 31)])
def test_bad_audio_is_refused(tmp_path, body):
    client, _, config = paired(tmp_path)
    answer = client.post("/recognize", content=body, headers={"Authorization": f"Bearer {config.token}"})
    assert answer.status_code == 400


def test_a_model_still_loading_is_reported(tmp_path):
    client, _ = server(tmp_path, start=False)
    with pytest.raises(RemoteSpeechError, match="loading"):
        RemoteRecognizer(RemoteConfig("http://gpu:8766", "t", "gpu"), client=client)


def test_pairing_uses_the_speech_server_client(tmp_path):
    client, _ = server(tmp_path)
    assert pair_with("gpu:8766", "123456", client=client).name == "gpu-box"


def test_the_loader_needs_a_pairing(tmp_path):
    load = loader(RemoteConfigStore(tmp_path / "listen_remote.json"))
    with pytest.raises(ListenUnavailableError, match="ghép cặp"):
        load("whisper-remote")
