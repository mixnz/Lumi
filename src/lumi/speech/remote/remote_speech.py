"""The game PC's side of a speech server: pairing, a ``Synthesizer`` that calls it, and a fallback.

The fallback never loads a model: it only uses a local engine that is already loaded.
"""

import json
import logging
import os
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import httpx
import numpy as np

from lumi.speech.remote.speech_wav import decode_wav

logger = logging.getLogger(__name__)

DEFAULT_PORT = 8765
TIMEOUT_S = 10.0
RETRY_AFTER_S = 15.0  # after a failure the server is left alone this long (lines go to the fallback or are skipped)


class RemoteSpeechError(RuntimeError):
    """The speech server cannot be used (unreachable, not paired, not ready, refused the line)."""


def normalize_address(address: str, default_port: int = DEFAULT_PORT) -> str:
    """``"192.168.1.5"`` / ``"host:9000"`` / ``"http://host:9000/"`` -> ``"http://host:port"``."""
    text = address.strip().rstrip("/")
    if not text:
        raise ValueError("The address is empty.")
    if "://" not in text:
        text = "http://" + text
    scheme, _, rest = text.partition("://")
    if scheme not in ("http", "https") or not rest or "/" in rest:
        raise ValueError("The address must look like host or host:port.")
    return text if ":" in rest.rsplit("]", 1)[-1] else f"{text}:{default_port}"


def _error_text(response: httpx.Response) -> str:
    try:
        return str(response.json().get("detail") or response.text)
    except ValueError:
        return response.text or f"HTTP {response.status_code}"


def _call(client: httpx.Client, method: str, path: str, **kwargs) -> httpx.Response:
    try:
        response = client.request(method, path, **kwargs)
    except httpx.HTTPError as exc:
        raise RemoteSpeechError(f"Cannot reach the speech server: {exc.__class__.__name__}") from exc
    if response.status_code >= 400:
        raise RemoteSpeechError(_error_text(response))
    return response


def fetch_info(address: str, timeout: float = 3.0, client: httpx.Client | None = None) -> dict:
    own = client or httpx.Client(base_url=normalize_address(address), timeout=timeout)
    try:
        return _call(own, "GET", "/info").json()
    finally:
        if client is None:
            own.close()


def pair_with(address: str, code: str, timeout: float = TIMEOUT_S, client: httpx.Client | None = None) -> "RemoteConfig":
    """Exchange the one-time ``code`` for a token. Raises ``RemoteSpeechError`` with the server's reason."""
    url = normalize_address(address)
    own = client or httpx.Client(base_url=url, timeout=timeout)
    try:
        token = _call(own, "POST", "/pair", json={"code": code}).json()["token"]
        name = _call(own, "GET", "/info").json().get("name") or url
    finally:
        if client is None:
            own.close()
    return RemoteConfig(url, token, str(name))


@dataclass(frozen=True)
class RemoteConfig:
    url: str
    token: str
    name: str


class RemoteConfigStore:
    """``data/speech_remote.json``: the paired server (the token stays in this file, never in an answer)."""

    def __init__(self, path: Path) -> None:
        self._path = path

    def get(self) -> RemoteConfig | None:
        try:
            data = json.loads(self._path.read_text(encoding="utf-8"))
            return RemoteConfig(str(data["url"]), str(data["token"]), str(data.get("name") or data["url"]))
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def save(self, config: RemoteConfig) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        temp = self._path.with_name(self._path.name + ".tmp")
        temp.write_text(json.dumps({"url": config.url, "token": config.token, "name": config.name}), encoding="utf-8")
        os.replace(temp, self._path)

    def clear(self) -> None:
        try:
            self._path.unlink()
        except OSError:
            pass


class RemoteSynthesizer:
    """``Synthesizer`` that asks a paired speech server. ``sample_rate`` follows the last audio received."""

    def __init__(self, config: RemoteConfig, timeout: float = TIMEOUT_S, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(base_url=config.url, timeout=timeout)
        self._headers = {"Authorization": f"Bearer {config.token}"}
        self._voices: list[tuple[str, str]] | None = None
        info = _call(self._client, "GET", "/info").json()
        self.sample_rate = int(info.get("sample_rate") or 24000)

    def list_preset_voices(self) -> list[tuple[str, str]]:
        if self._voices is None:
            items = _call(self._client, "GET", "/voices", headers=self._headers).json()
            self._voices = [(item["label"], item["key"]) for item in items]
        return list(self._voices)

    def synthesize(self, text: str, voice_key: str) -> np.ndarray:
        response = _call(self._client, "POST", "/synthesize", headers=self._headers, json={"text": text, "voice": voice_key})
        try:
            audio, rate = decode_wav(response.content)
        except ValueError as exc:
            raise RemoteSpeechError(str(exc)) from exc
        self.sample_rate = rate
        return audio

    def close(self) -> None:
        self._client.close()


class FallbackSynthesizer:
    """The remote server first; when it fails, an already loaded local engine (``local()``), else the error.

    ``sample_rate`` is that of the engine that made the last line, so read it right after ``synthesize``.
    """

    def __init__(
        self,
        remote: RemoteSynthesizer,
        local: Callable[[], object | None],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._remote = remote
        self._local = local
        self._clock = clock
        self._down_until = 0.0
        self.sample_rate = remote.sample_rate

    def list_preset_voices(self) -> list[tuple[str, str]]:
        try:
            return self._remote.list_preset_voices()
        except RemoteSpeechError:
            local = self._local()
            if local is None:
                raise
            return local.list_preset_voices()

    def synthesize(self, text: str, voice_key: str) -> np.ndarray:
        error: RemoteSpeechError | None = None
        if self._clock() >= self._down_until:
            try:
                audio = self._remote.synthesize(text, voice_key)
                self.sample_rate = self._remote.sample_rate
                return audio
            except RemoteSpeechError as exc:
                error, self._down_until = exc, self._clock() + RETRY_AFTER_S
                logger.warning("The speech server failed (%s); using a loaded local engine if there is one", exc)
        local = self._local()
        if local is None:
            raise error or RemoteSpeechError("The speech server is not answering and no local engine is loaded.")
        keys = [key for _, key in local.list_preset_voices()]
        audio = local.synthesize(text, voice_key if voice_key in keys else keys[0])  # the same name if it exists
        self.sample_rate = int(local.sample_rate)
        return audio
