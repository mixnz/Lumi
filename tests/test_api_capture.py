import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from lumi.api import create_app
from lumi.screen.grabber import ImageFileGrabber
from lumi.screen.sources import SourceInfo
from lumi.screen.capture_service import CaptureService
from lumi.config import Settings
from lumi.ocr.engines import EngineRegistry, OcrUnavailableError
from lumi.screen.regions import Region


class FakeLister:
    def list_sources(self):
        return [
            SourceInfo("monitor:1", "monitor", "Screen 1", 2000, 1000),
            SourceInfo("window:42", "window", "Some window", 800, 600),
        ]


class RecordingEngine:
    name = "windows"

    def __init__(self):
        self.shapes = []

    def recognize(self, rgb):
        self.shapes.append(rgb.shape)
        return "recognised text"


class FakeTranslator:
    def translate(self, text, recent):
        return text


class FakeSynth:
    sample_rate = 1000

    def list_preset_voices(self):
        return [("V", "v")]

    def synthesize(self, text, voice_key):
        return np.zeros(10, dtype=np.float32)


class FakePlayer:
    def play(self, audio, sample_rate):
        pass


@pytest.fixture
def env(tmp_path):
    big = tmp_path / "big.png"  # wider than the preview limit
    Image.fromarray(np.full((1000, 2000, 3), 90, dtype=np.uint8)).save(big)
    engine = RecordingEngine()

    def unavailable():
        raise OcrUnavailableError("Not installed here.")

    registry = EngineRegistry(
        {"windows": lambda: engine, "rapidocr": unavailable},
        availability={"windows": lambda: True, "rapidocr": lambda: False},
    )
    service = CaptureService(
        grabber=ImageFileGrabber({"monitor:1": big}),
        lister=FakeLister(),
        engines=registry,
    )
    settings = Settings(data_dir=tmp_path)
    app = create_app(settings, FakeTranslator(), lambda p: FakeSynth(), FakePlayer(), capture=service)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        yield client, engine


REGION = {"name": "dialogue", "x": 0.1, "y": 0.8, "w": 0.5, "h": 0.1, "action": "speak", "engine": "windows"}


def test_sources_lists_screens_windows_and_engine_availability(env):
    client, _ = env
    data = client.get("/api/sources").json()
    assert [s["id"] for s in data["sources"]] == ["monitor:1", "window:42"]
    assert data["engines"] == {"windows": True, "rapidocr": False}


def test_capture_status_before_during_and_after(env):
    client, _ = env
    assert client.get("/api/capture").json() == {"running": False, "source_id": None, "frame": None, "still": False}
    status = client.post("/api/capture", json={"source_id": "monitor:1"}).json()
    assert status["running"] and status["source_id"] == "monitor:1"
    assert status["frame"]["width"] == 2000 and status["frame"]["height"] == 1000
    assert client.delete("/api/capture").json()["running"] is False


def test_starting_an_unknown_source_is_a_400(env):
    client, _ = env
    response = client.post("/api/capture", json={"source_id": "monitor:9"})
    assert response.status_code == 400 and "Unknown source" in response.json()["detail"]


def test_preview_is_a_downscaled_jpeg_only_while_capturing(env):
    client, _ = env
    assert client.get("/api/capture/preview").status_code == 404
    client.post("/api/capture", json={"source_id": "monitor:1"})
    response = client.get("/api/capture/preview")
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    assert "no-store" in response.headers["cache-control"]
    image = Image.open(io.BytesIO(response.content))
    assert image.size == (1280, 640)  # 2000x1000 scaled to the width limit, aspect kept


def test_regions_round_trip_and_validation(env):
    client, _ = env
    assert client.get("/api/regions").json() == []
    full = dict(REGION, mode="auto")  # the mode defaults to automatic
    assert client.put("/api/regions", json=[REGION]).json() == [full]
    assert client.get("/api/regions").json() == [full]
    manual = dict(REGION, mode="manual")
    assert client.put("/api/regions", json=[manual]).json() == [manual]
    assert client.put("/api/regions", json=[dict(REGION, mode="sometimes")]).status_code == 400
    client.put("/api/regions", json=[REGION])
    bad = dict(REGION, w=0.0)
    response = client.put("/api/regions", json=[bad])
    assert response.status_code == 400
    assert client.get("/api/regions").json() == [full]  # unchanged
    assert client.put("/api/regions", json={"not": "a list"}).status_code == 400


def test_ocr_test_needs_a_frame_then_reads_the_cropped_region(env):
    client, engine = env
    assert client.post("/api/ocr-test", json={"region": REGION}).status_code == 409
    client.post("/api/capture", json={"source_id": "monitor:1"})
    result = client.post("/api/ocr-test", json={"region": REGION}).json()
    assert result["text"] == "recognised text" and result["ms"] >= 0
    assert result["box"] == [200, 800, 1200, 900]  # ratios of the 2000x1000 frame
    assert engine.shapes == [(100, 1000, 3)]


def test_ocr_test_reports_an_unavailable_engine_and_bad_regions(env):
    client, _ = env
    client.post("/api/capture", json={"source_id": "monitor:1"})
    response = client.post("/api/ocr-test", json={"region": dict(REGION, engine="rapidocr")})
    assert response.status_code == 503 and "Not installed" in response.json()["detail"]
    assert client.post("/api/ocr-test", json={"region": dict(REGION, x=0.9)}).status_code == 400
    assert client.post("/api/ocr-test", json={"nothing": 1}).status_code == 400


def test_a_snapshot_keeps_one_picture_and_releases_the_source(env):
    client, _ = env
    status = client.post("/api/capture/snapshot", json={"source_id": "monitor:1"}).json()
    assert status["running"] is False and status["still"] is True and status["frame"]["width"] == 2000
    assert client.get("/api/capture").json()["still"] is True
    response = client.get("/api/capture/preview")
    assert response.status_code == 200 and response.headers["content-type"] == "image/jpeg"
    region = {"name": "R", "x": 0.1, "y": 0.1, "w": 0.5, "h": 0.2, "action": "speak", "engine": "windows"}
    assert client.post("/api/ocr-test", json={"region": region}).status_code == 200  # works on the picture


def test_a_snapshot_while_reading_uses_the_live_frame_and_refuses_another_source(env):
    client, _ = env
    client.post("/api/capture", json={"source_id": "monitor:1"})
    status = client.post("/api/capture/snapshot", json={"source_id": "monitor:1"}).json()
    assert status["running"] is True and status["still"] is False
    assert client.post("/api/capture/snapshot", json={"source_id": "monitor:2"}).status_code == 400
    assert client.get("/api/capture").json()["running"] is True  # still capturing


def test_the_last_frame_stays_as_a_picture_after_reading_stops(env):
    client, _ = env
    client.post("/api/capture", json={"source_id": "monitor:1"})
    status = client.delete("/api/capture").json()
    assert status["running"] is False and status["still"] is True
    assert client.get("/api/capture/preview").status_code == 200


def test_a_snapshot_of_an_unknown_source_is_a_400(env):
    client, _ = env
    assert client.post("/api/capture/snapshot", json={"source_id": "monitor:9"}).status_code == 400


def test_a_vietnamese_read_test_uses_vietocr_not_the_region_engine(tmp_path):
    class Vietnamese:
        def recognize(self, rgb):
            return "Xin chào."

    image = tmp_path / "vi.png"
    Image.fromarray(np.zeros((100, 200, 3), np.uint8)).save(image)
    service = CaptureService(ImageFileGrabber({"monitor:1": image}), None, EngineRegistry({"vietocr": lambda language: Vietnamese()}))
    service.set_language("vi")
    service.snapshot("monitor:1")
    assert service.test_ocr(Region("Sub", 0.1, 0.1, 0.5, 0.5, engine="windows"))["text"] == "Xin chào."
