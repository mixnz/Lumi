"""What any device on the trusted network may use: the page, the status, a line to translate, the events."""

import asyncio
import logging

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

from lumi import __version__
from lumi.config import ENGINE_CHOICES, Settings
from lumi.hub import EventHub
from lumi.screen.ocr_source import OcrSource
from lumi.pipeline import Pipeline
from lumi.profiles import ProfileManager
from lumi.routes.guards import may_control
from lumi.speech.speech_control import SpeechControl
from lumi.state_monitor import StateMonitor
from lumi.web_page import WEB_DIR, render_index

logger = logging.getLogger(__name__)

MAX_TEXT_CHARS = 2000


class TextIn(BaseModel):
    text: str


def build_router(
    settings: Settings, hub: EventHub, pipeline: Pipeline, profiles: ProfileManager,
    speech: SpeechControl, ocr_source: OcrSource, monitor: StateMonitor,
) -> APIRouter:
    router = APIRouter()

    @router.get("/")
    def index() -> HTMLResponse:
        return HTMLResponse(render_index(WEB_DIR))

    @router.post("/api/text", status_code=202)
    def post_text(body: TextIn) -> dict:
        text = body.text.strip()
        if not text:
            raise HTTPException(400, "The text is empty.")
        if len(text) > MAX_TEXT_CHARS:
            raise HTTPException(400, f"The text is longer than {MAX_TEXT_CHARS} characters.")
        pipeline.submit(text)
        return {"queued": True}

    @router.get("/api/status")
    def get_status() -> dict:
        active = profiles.active()
        return {
            "version": __version__,
            "engine": speech.host.status(),
            "profiles": list(ENGINE_CHOICES),
            "translator": {
                "base_url": settings.translator_base_url,
                "model": settings.translator_model,
                "configured": bool(settings.translator_model or settings.translator_provider),
            },
            "profile": {"id": active.id, "name": active.name, "startup_error": profiles.startup_error},
            "watch": ocr_source.status(),
            "speech": {"waiting": speech.router.waiting},
        }

    @router.websocket("/ws")
    async def websocket(ws: WebSocket) -> None:
        await ws.accept()
        sees_state = may_control(settings, ws)  # other computers only follow the subtitles
        queue = hub.subscribe(sees_state)
        try:
            await ws.send_json({"type": "engine", **speech.host.status()})
            if sees_state:
                await ws.send_json(await asyncio.to_thread(monitor.snapshot))
                monitor.forget()  # a change between the two must still reach this client

            async def pump() -> None:
                while True:
                    await ws.send_json(await queue.get())

            sender = asyncio.create_task(pump())
            receiver = asyncio.create_task(ws.receive_text())  # ends when the client leaves
            done, pending = await asyncio.wait({sender, receiver}, return_when=asyncio.FIRST_COMPLETED)
            for task in pending:
                task.cancel()
            for task in done:
                if task.exception() and not isinstance(task.exception(), WebSocketDisconnect):
                    logger.debug("WebSocket closed: %r", task.exception())
        finally:
            hub.unsubscribe(queue)

    return router
