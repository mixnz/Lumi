"""The speech engine and the paired speech server."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from lumi.speech.engine_host import EngineBusyError
from lumi.speech.remote.remote_speech import RemoteSpeechError
from lumi.speech.speech_control import ENGINES, SpeechControl


class SpeechEngineIn(BaseModel):
    profile: str


class SpeechPairIn(BaseModel):
    address: str
    code: str


def build_router(speech: SpeechControl, local: list) -> APIRouter:
    router = APIRouter(dependencies=local)

    @router.post("/api/engine", status_code=202)
    def post_engine(body: SpeechEngineIn) -> dict:
        if body.profile not in ENGINES:
            raise HTTPException(400, f"Unknown engine {body.profile!r}.")
        try:
            speech.host.load(body.profile)
        except EngineBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        return {"loading": body.profile}

    @router.get("/api/speech-server")
    def get_speech_server() -> dict:
        return speech.server_view()

    @router.post("/api/speech-server/pair")
    def post_speech_server_pair(body: SpeechPairIn) -> dict:
        try:
            speech.pair(body.address, body.code)
        except (ValueError, RemoteSpeechError) as exc:
            raise HTTPException(400, str(exc)) from exc
        return speech.server_view()

    @router.get("/api/speech-server/discover")
    def get_speech_server_discover() -> list[dict]:
        """Speech servers announcing themselves on this network (listens for a few seconds)."""
        return speech.discover()

    @router.get("/api/speech-server/status")
    def get_speech_server_status(address: str = "") -> dict:
        """Whether a server answers and what it is doing; no ``address`` means the paired one."""
        found = speech.server_status(address)
        if found is None:
            raise HTTPException(400, "No server address.")
        return found

    @router.delete("/api/speech-server")
    def delete_speech_server() -> dict:
        try:
            speech.unpair()
        except EngineBusyError as exc:
            raise HTTPException(409, str(exc)) from exc
        return speech.server_view()

    return router
