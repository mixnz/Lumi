"""The speech server: the TTS engine behind a small HTTP API, for a game PC on the same network.

Routes (see ``docs/modules/speech-server.md``): ``GET /info`` (open), ``POST /pair`` (one-time code),
``GET /voices`` and ``POST /synthesize`` (bearer token from pairing).
"""

import logging
import threading
import time
from collections.abc import Callable

from fastapi import Depends, FastAPI, Header, HTTPException, Response
from pydantic import BaseModel

from lumi import __version__
from lumi.speech.remote.speech_pairing import PairingError, PairingStore
from lumi.speech.remote.speech_wav import encode_wav

logger = logging.getLogger(__name__)

MAX_TEXT_CHARS = 2000


class ServerEngine:
    """The engine of the server: loads in the background, states ``loading`` | ``ready`` | ``failed``."""

    def __init__(
        self, factory: Callable[[str], object], profile: str, on_done: Callable[[], None] = lambda: None
    ) -> None:
        self._on_done = on_done
        self.profile = profile
        self.state = "loading"
        self.error: str | None = None
        self.synthesizer = None
        self._factory = factory
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="lumi-speech-engine", daemon=True)
        self._thread.start()

    def join(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(timeout)

    def _run(self) -> None:
        try:
            self.synthesizer = self._factory(self.profile)
            self.state = "ready"
        except Exception as exc:
            logger.exception("Loading the %s engine failed", self.profile)
            self.error, self.state = str(exc) or exc.__class__.__name__, "failed"
        self._on_done()


PAIRED_EVENT = "A game PC paired with this server."


def _shorten(text: str, limit: int = 70) -> str:
    one_line = " ".join(text.split())
    return f'"{one_line[:limit]}{"..." if len(one_line) > limit else ""}"'


class PairIn(BaseModel):
    code: str


class SynthesizeIn(BaseModel):
    text: str
    voice: str


def create_speech_app(
    engine: ServerEngine, pairing: PairingStore, name: str, on_event: Callable[[str], None] = lambda line: None
) -> FastAPI:
    """``on_event`` gets one short line per request worth showing to the person at the server's terminal."""
    app = FastAPI(title="Lumi speech server")

    def require_token(authorization: str | None = Header(default=None)) -> None:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not pairing.check(token.strip()):
            raise HTTPException(401, "Pair with this server first.")

    def ready_synthesizer():
        if engine.state != "ready" or engine.synthesizer is None:
            raise HTTPException(503, f"The speech engine is {engine.state}.")
        return engine.synthesizer

    @app.get("/info")
    def info() -> dict:
        synthesizer = engine.synthesizer
        return {
            "name": name,
            "version": __version__,
            "profile": engine.profile,
            "state": engine.state,
            "error": engine.error,
            "sample_rate": getattr(synthesizer, "sample_rate", None),
        }

    @app.post("/pair")
    def pair(body: PairIn) -> dict:
        try:
            token = pairing.pair(body.code)
        except PairingError as exc:
            on_event(f"Pairing refused: {exc}")
            raise HTTPException(429 if exc.locked else 403, str(exc)) from exc
        on_event(PAIRED_EVENT)
        return {"token": token}

    @app.get("/voices", dependencies=[Depends(require_token)])
    def voices() -> list[dict]:
        return [{"label": label, "key": key} for label, key in ready_synthesizer().list_preset_voices()]

    @app.post("/synthesize", dependencies=[Depends(require_token)])
    def synthesize(body: SynthesizeIn) -> Response:
        synthesizer = ready_synthesizer()
        text = body.text.strip()
        if not text or len(text) > MAX_TEXT_CHARS:
            raise HTTPException(400, f"The text must be 1 to {MAX_TEXT_CHARS} characters.")
        if body.voice not in {key for _, key in synthesizer.list_preset_voices()}:
            raise HTTPException(400, f"Unknown voice {body.voice!r}.")
        started = time.monotonic()
        try:
            audio = synthesizer.synthesize(text, body.voice)
        except Exception as exc:
            logger.warning("Synthesis failed", exc_info=True)
            on_event(f"Failed ({exc}): {_shorten(text)}")
            raise HTTPException(500, f"Synthesis failed: {exc}") from exc
        rate = int(synthesizer.sample_rate)
        on_event(f"Spoke {len(audio) / rate:.1f} s of audio in {time.monotonic() - started:.2f} s: {_shorten(text)}")
        return Response(encode_wav(audio, rate), media_type="audio/wav")

    return app
