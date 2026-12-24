"""The recognition server: speech to words on a machine with a GPU, for a game PC on the same network.

Routes (see ``docs/modules/audio-input.md``): ``GET /info`` (open), ``POST /pair`` (one-time code),
``POST /recognize`` (bearer token; body: 16 kHz mono int16, little-endian).
"""

import threading
from collections.abc import Callable

import numpy as np
from fastapi import Body, Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

from lumi import __version__
from lumi.listen.base import RATE
from lumi.speech.remote.speech_pairing import PairingError, PairingStore
from lumi.speech.remote.speech_server import ServerEngine

MAX_AUDIO_BYTES = 30 * RATE * 2


class PairIn(BaseModel):
    code: str


def create_listen_app(
    engine: ServerEngine, pairing: PairingStore, name: str, on_event: Callable[[str], None] = lambda line: None
) -> FastAPI:
    """``engine`` loads a ``SpeechRecognizer``; ``on_event`` gets one line per pairing or refusal."""
    app = FastAPI(title="Lumi recognition server")
    one_at_a_time = threading.Lock()

    def require_token(authorization: str | None = Header(default=None)) -> None:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not pairing.check(token.strip()):
            raise HTTPException(401, "Pair with this server first.")

    @app.get("/info")
    def info() -> dict:
        return {
            "name": name,
            "version": __version__,
            "model": engine.profile,
            "state": engine.state,
            "error": engine.error,
        }

    @app.post("/pair")
    def pair(body: PairIn) -> dict:
        try:
            token = pairing.pair(body.code)
        except PairingError as exc:
            on_event(f"Pairing refused: {exc}")
            raise HTTPException(429 if exc.locked else 403, str(exc)) from exc
        on_event("A game PC paired with this server.")
        return {"token": token}

    @app.post("/recognize", dependencies=[Depends(require_token)])
    def recognize(audio: bytes = Body(default=b"", media_type="application/octet-stream")) -> dict:
        if engine.state != "ready" or engine.synthesizer is None:
            raise HTTPException(503, f"The model is {engine.state}.")
        if not audio or len(audio) % 2 or len(audio) > MAX_AUDIO_BYTES:
            raise HTTPException(400, "The audio must be at most 30 seconds of 16-bit samples.")
        samples = np.frombuffer(audio, "<i2").astype(np.float32) / 32768
        with one_at_a_time:
            words = engine.synthesizer.recognize(samples)
        return {"words": [{"text": w.text, "start": w.start, "end": w.end} for w in words]}

    return app
