"""The game PC's side of a recognition server: a ``SpeechRecognizer`` that asks it."""

from collections.abc import Callable

import httpx
import numpy as np

from lumi.speech.remote.remote_speech import RemoteConfig, RemoteConfigStore, RemoteSpeechError, normalize_address

from . import model_files
from .base import SpeechRecognizer, VoiceDetector, Word

REMOTE = "whisper-remote"
DEFAULT_PORT = 8766
TIMEOUT_S = 5.0
NOT_PAIRED = "Chưa ghép cặp với máy nhận giọng nói."


def listen_address(address: str) -> str:
    return normalize_address(address, DEFAULT_PORT)


def _call(client: httpx.Client, method: str, path: str, **kwargs) -> dict:
    try:
        response = client.request(method, path, **kwargs)
        data = response.json()
    except (httpx.HTTPError, ValueError) as exc:
        raise RemoteSpeechError(f"Cannot reach the recognition server: {exc.__class__.__name__}") from exc
    if response.status_code >= 400:
        raise RemoteSpeechError(str(data.get("detail") or f"HTTP {response.status_code}"))
    return data


class RemoteRecognizer:
    def __init__(self, config: RemoteConfig, timeout: float = TIMEOUT_S, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(base_url=config.url, timeout=timeout)
        self._headers = {"Authorization": f"Bearer {config.token}", "Content-Type": "application/octet-stream"}
        state = _call(self._client, "GET", "/info").get("state")
        if state != "ready":
            raise RemoteSpeechError(f"The model on that machine is {state}.")

    def recognize(self, samples: np.ndarray) -> list[Word]:
        audio = (np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes()
        data = _call(self._client, "POST", "/recognize", headers=self._headers, content=audio)
        return [Word(str(w["text"]), float(w["start"]), float(w["end"])) for w in data["words"]]


def loader(store: RemoteConfigStore) -> Callable[[str], tuple[SpeechRecognizer, VoiceDetector]]:
    """``ListenSource``'s ``load_models``: the paired server for ``REMOTE``, else the models on this PC.

    Voice detection always runs here, so only speech is sent over the network.
    """

    def load(kind: str) -> tuple[SpeechRecognizer, VoiceDetector]:
        if kind != REMOTE:
            return model_files.load(kind)
        config = store.get()
        if config is None:
            raise model_files.ListenUnavailableError(NOT_PAIRED)
        detector = model_files.load_detector()
        try:
            return RemoteRecognizer(config), detector
        except RemoteSpeechError as exc:
            raise model_files.ListenUnavailableError(f"Máy nhận giọng nói: {exc}") from exc

    return load
