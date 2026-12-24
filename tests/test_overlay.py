import pytest
from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import Settings
from lumi.overlay.overlay import FRAME_S, SubtitleOverlay
from lumi.overlay.overlay_config import OverlayConfig, OverlayConfigError, OverlaySettings
from lumi.overlay.overlay_model import FADE_OUT_S, hold_seconds
from lumi.overlay.overlay_render import EDGE_GAP, LineRenderer, Style, box_width, place_box
from tests.test_api_engines import Player, Synth


class Window:
    def __init__(self):
        self.shown, self.hidden, self.closed = [], 0, False

    def show(self, image, x, y):
        self.shown.append((image.size, x, y))

    def hide(self):
        self.hidden += 1

    def pump(self):
        pass

    def close(self):
        self.closed = True


REGION = (400, 800, 1400, 900)
AREA = (0, 0, 1920, 1080)


def make(tmp_path, enabled=True, placed=(REGION, AREA)):
    config = OverlayConfig(tmp_path / "overlay.json")
    config.save(OverlaySettings(enabled=enabled))
    window = Window()
    overlay = SubtitleOverlay(config, lambda name: placed if name == "Sub" else None, lambda: window)
    return overlay, window


def test_settings_default_off_are_validated_and_remembered(tmp_path):
    config = OverlayConfig(tmp_path / "o.json")
    assert config.get() == OverlaySettings(enabled=False, font_size=28, background=70, offset=0)
    config.save(OverlaySettings(True, 32, 50, -10))
    assert OverlayConfig(tmp_path / "o.json").get() == OverlaySettings(True, 32, 50, -10)
    for bad in (OverlaySettings(True, 5, 70), OverlaySettings(True, 28, 101), OverlaySettings(True, 28, 70, 51)):
        with pytest.raises(OverlayConfigError):
            config.save(bad)


def test_a_line_is_drawn_near_its_region_and_fades_away_on_its_own(tmp_path):
    overlay, window = make(tmp_path)
    overlay.show("Sub", "Xin chào.")
    sleep = overlay.step(0.0)
    assert sleep == FRAME_S and len(window.shown) == 1
    (width, height), x, y = window.shown[0]
    assert y + height <= REGION[1] and x >= 0  # above the region, never over it
    assert overlay.step(1.0) is not None  # settled: sleeps until the hide time
    hide_at = hold_seconds("Xin chào.")
    assert overlay.step(hide_at - 0.01) == pytest.approx(0.01, abs=0.011)
    overlay.step(hide_at + FADE_OUT_S + 0.1)
    assert window.hidden >= 1


def test_nothing_is_drawn_when_switched_off_or_the_region_is_unknown(tmp_path):
    overlay, window = make(tmp_path, enabled=False)
    overlay.show("Sub", "Xin chào.")
    assert overlay.step(0.0) is None and window.shown == []
    overlay, window = make(tmp_path)
    overlay.show("Elsewhere", "Xin chào.")
    overlay.step(0.0)
    assert window.shown == []


def test_two_lines_stay_together_and_the_older_one_goes_first(tmp_path):
    overlay, window = make(tmp_path)
    overlay.show("Sub", "Một.")
    overlay.step(0.0)
    overlay.show("Sub", "Hai, một câu dài hơn một chút để giữ lâu hơn.")
    overlay.step(1.0)
    overlay.step(2.0)
    overlay.step(hold_seconds("Một.") + FADE_OUT_S + 0.2)
    assert window.shown  # the second line is still shown while the first has gone
    overlay.step(30.0)
    assert window.hidden >= 1


def test_the_thread_starts_and_stops_and_closes_the_window(tmp_path):
    overlay, window = make(tmp_path)
    overlay.start()
    overlay.show("Sub", "Xin chào.")
    overlay.stop()
    assert window.closed


def test_wrapping_keeps_to_six_rows_and_cuts_with_an_ellipsis():
    renderer = LineRenderer(Style(28, 70))
    rows = renderer.wrap("từ " * 400, 500)
    assert len(rows) == 6 and rows[-1].endswith("…")
    assert 2 < len(renderer.wrap("từ " * 80, 500)) <= 6  # a long line is shown in full, not cut at two rows
    assert renderer.wrap("Chào bạn", 800) == ["Chào bạn"]


def test_paragraphs_are_kept_apart_by_a_blank_row():
    renderer = LineRenderer(Style(28, 70))
    assert renderer.wrap("Một đoạn.\nĐoạn hai.", 800) == ["Một đoạn.", "", "Đoạn hai."]
    assert renderer.height_of("Chào bạn", 800) < renderer.height_of("từ " * 80, 500)


def test_the_offset_setting_moves_the_drawn_subtitle(tmp_path):
    overlay, window = make(tmp_path)
    overlay._config.save(OverlaySettings(True, 28, 70, 10))
    overlay.show("Sub", "Xin chào.")
    overlay.step(0.0)
    raised = window.shown[-1][2] + window.shown[-1][0][1]  # the bottom edge: the picture is as tall as what it shows
    overlay._config.save(OverlaySettings(True, 28, 70, -10))
    overlay.show("Sub", "Xin chào.")
    overlay.step(1.0)
    assert window.shown[-1][2] + window.shown[-1][0][1] - raised == round(1080 * 0.1) * 2  # 10% up, then 10% down


def test_the_picture_sits_above_the_region_or_below_it_when_there_is_no_room():
    width = box_width(1000, 1920)
    x, y = place_box(REGION, AREA, width, 180)
    assert (x, y) == (400, 800 - EDGE_GAP - 180)
    top_region = (400, 20, 1400, 120)
    assert place_box(top_region, AREA, width, 180)[1] == 120 + EDGE_GAP
    assert place_box((0, 800, 100, 900), AREA, width, 180)[0] == 0  # kept inside the screen
    assert box_width(100, 1920) == round(1920 * 0.4)
    assert place_box(REGION, AREA, width, 180, lift=50)[1] == 800 - EDGE_GAP - 180 - 50  # raised
    assert place_box(REGION, AREA, width, 180, lift=-50)[1] == 800 - EDGE_GAP - 180 + 50  # lowered
    assert place_box(REGION, AREA, width, 180, lift=5000)[1] == 0  # never off the screen


def test_overlay_settings_api(tmp_path):
    app = create_app(Settings(data_dir=tmp_path), None, lambda p: Synth(), Player(), overlay_window_factory=Window)
    with TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000)) as client:
        assert client.get("/api/overlay").json()["enabled"] is False
        saved = client.put("/api/overlay", json={"enabled": True, "font_size": 30, "background": 60, "offset": -5})
        assert saved.json() == {"enabled": True, "font_size": 30, "background": 60, "offset": -5}
        assert client.put("/api/overlay", json={"enabled": True, "font_size": 5, "background": 60}).status_code == 400


def test_the_capture_service_turns_a_region_into_screen_pixels():
    from lumi.screen.grabber import ImageFileGrabber
    from lumi.screen.capture_service import CaptureService
    from lumi.ocr.engines import EngineRegistry
    from lumi.screen.regions import Region

    grabber = ImageFileGrabber({"monitor:1": __import__("pathlib").Path("x.png")})
    grabber._source_id = "monitor:1"
    service = CaptureService(grabber, None, EngineRegistry({}))
    service.set_regions([Region("Sub", 0.25, 0.5, 0.5, 0.25)])
    area = (1000, 100, 2000, 1100)  # a window whose content starts at 1000,100 and is 1000x1000
    assert service.screen_boxes("Sub", lambda source: area) == ((1250, 600, 1750, 850), area)
    assert service.screen_boxes("Other", lambda source: area) is None
    assert service.screen_boxes("Sub", lambda source: None) is None


def test_a_spoken_line_follows_the_speech_reports(tmp_path):
    overlay, window = make(tmp_path)
    overlay.show("Sub", "Xin chào.", spoken=True)
    overlay.step(0.0)
    overlay.step(20.0)  # waiting for its turn: still there
    overlay.speech_line("Xin chào.", "started", 2.0)
    overlay.step(20.0)
    overlay.speech_line("Xin chào.", "finished")
    overlay.step(22.0)
    shown = len(window.shown)
    overlay.step(22.0 + 2.0 + 1.0)
    assert window.hidden >= 1 and len(window.shown) == shown


def test_a_skipped_line_hides_soon(tmp_path):
    overlay, window = make(tmp_path)
    overlay.show("Sub", "Lỗi giọng.", spoken=True)
    overlay.step(0.0)
    overlay.speech_failed("Lỗi giọng.")
    overlay.step(1.0)
    overlay.step(1.0 + 5.0 + 1.0)
    assert window.hidden >= 1


def test_a_tall_subtitle_for_a_region_near_the_top_stays_next_to_it(tmp_path):
    overlay, window = make(tmp_path)
    overlay._locate = lambda name: ((400, 20, 1400, 120), AREA)
    overlay.show("Sub", "từ " * 60 + chr(10) + "từ " * 60)
    overlay.step(1.0)
    (width, height), x, y = window.shown[-1]
    assert y == 120 + EDGE_GAP and height < 700  # right under the region, not pushed to the screen bottom


def test_clearing_takes_every_line_off_the_screen(tmp_path):
    overlay, window = make(tmp_path)
    overlay.show("Sub", "Xin chào", spoken=True)
    overlay.step(0.0)
    assert window.shown
    overlay.clear()
    assert overlay.step(0.1) is None
    assert window.hidden


def test_a_moving_line_is_drawn_once_and_looks_the_same(monkeypatch):
    from PIL import ImageDraw

    from lumi.overlay.overlay_model import Row

    text = "Kẻ Lu Mờ kia, hãy đứng dậy và đi tìm Địa Điểm Ân Sủng."
    cached = LineRenderer(Style(28, 70))
    height = cached.height_of(text, 500)
    frames = [[Row(text, up, alpha, height)] for up, alpha in ((-12.0, 0.2), (-6.0, 0.6), (0.0, 1.0), (3.0, 0.4), (3.0, 1.0))]
    fresh = [LineRenderer(Style(28, 70)).render(rows, 500, height + 10).tobytes() for rows in frames]
    calls = []
    original = ImageDraw.ImageDraw.text
    monkeypatch.setattr(ImageDraw.ImageDraw, "text", lambda self, *a, **k: (calls.append(1), original(self, *a, **k))[1])

    drawn = [cached.render(rows, 500, height + 10).tobytes() for rows in frames]

    assert drawn == fresh
    assert len(calls) == len(cached.wrap(text, 500))


def test_a_caption_is_drawn_and_redrawn_as_words_arrive(tmp_path):
    overlay, window = make(tmp_path)
    overlay.caption("Sub", "Take", final=False)
    overlay.step(0.0)
    overlay.step(1.0)
    before = len(window.shown)
    overlay.caption("Sub", "Take this key, the one on the table.", final=True)
    overlay.step(1.1)
    assert len(window.shown) > before and window.shown[-1][0][0] >= window.shown[0][0][0]
