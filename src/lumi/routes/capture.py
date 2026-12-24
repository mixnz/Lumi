"""The source on screen: capture it, look at it, try the OCR, and start or stop reading it."""

from typing import Any

from fastapi import APIRouter, Body, HTTPException, Response
from pydantic import BaseModel

from lumi.screen.grabber import CaptureError
from lumi.screen.capture_service import CaptureService, NoFrameError
from lumi.ocr.engines import OcrUnavailableError
from lumi.screen.regions import RegionError, regions_from_data
from lumi.listen.source import ListenError
from lumi.watch import WatchSwitch


class SourceIn(BaseModel):
    source_id: str


class WatchIn(BaseModel):
    source_id: str | None = None  # the window to hear (profiles that read sound)


def build_router(capture: CaptureService, watch: WatchSwitch, local: list) -> APIRouter:
    router = APIRouter(dependencies=local)

    @router.get("/api/watch")
    def get_watch() -> dict:
        return watch.status()

    @router.post("/api/watch")
    def post_watch(body: WatchIn | None = None) -> dict:
        try:
            watch.start(body.source_id if body else None)
        except ListenError as exc:
            raise HTTPException(400, str(exc)) from exc
        return watch.status()

    @router.delete("/api/watch")
    def delete_watch() -> dict:
        watch.stop()
        return watch.status()

    @router.get("/api/sources")
    def get_sources() -> dict:
        return {
            "sources": [s.to_dict() for s in capture.list_sources()],
            "engines": capture.engine_availability(),
        }

    @router.get("/api/capture")
    def get_capture() -> dict:
        return capture.status()

    @router.post("/api/capture")
    def post_capture(body: SourceIn) -> dict:
        try:
            return capture.start(body.source_id)
        except CaptureError as exc:
            raise HTTPException(400, str(exc)) from exc

    @router.post("/api/capture/snapshot")
    def post_snapshot(body: SourceIn) -> dict:
        try:
            return capture.snapshot(body.source_id)
        except CaptureError as exc:
            raise HTTPException(400, str(exc)) from exc

    @router.delete("/api/capture")
    def delete_capture() -> dict:
        return capture.stop()

    @router.get("/api/capture/preview")
    def get_preview() -> Response:
        try:
            data = capture.preview_jpeg()
        except NoFrameError as exc:
            raise HTTPException(404, str(exc)) from exc
        return Response(data, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @router.post("/api/ocr-test")
    def post_ocr_test(body: Any = Body()) -> dict:
        try:
            (region,) = regions_from_data([body.get("region")] if isinstance(body, dict) else None)
            return capture.test_ocr(region)
        except (RegionError, ValueError) as exc:
            raise HTTPException(400, str(exc)) from exc
        except NoFrameError as exc:
            raise HTTPException(409, str(exc)) from exc
        except OcrUnavailableError as exc:
            raise HTTPException(503, str(exc)) from exc

    return router
