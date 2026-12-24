"""Developer mode: the read log exists only while it is on, and the overlay shows how a line was read."""

from fastapi.testclient import TestClient

from lumi.api import create_app
from lumi.config import Settings
from lumi.developer import DeveloperConfig, overlay_rows
from lumi.events import ReadingInfo, SubtitleEvent
from lumi.ocr.readings.read_log import READS
from lumi.screen.ocr_source import OcrSource
from lumi.overlay.overlay_model import OverlayModel
from lumi.overlay.overlay_render import LineRenderer, Style
from lumi.pipeline import Pipeline
from tests.test_api_engines import Player, Synth
from tests.test_ocr_source import SUB, Engine, Grabber, Registry, _settle

LOG = "ocr_reads.log"


def _app(tmp_path):
    return create_app(Settings(data_dir=tmp_path), None, lambda p: Synth(), Player())


def _client(app):
    return TestClient(app, base_url="http://127.0.0.1", client=("127.0.0.1", 50000))


def test_developer_mode_is_off_until_switched_on_and_is_remembered(tmp_path):
    config = DeveloperConfig(tmp_path / "developer.json")
    assert config.enabled() is False
    config.save(True)
    assert DeveloperConfig(tmp_path / "developer.json").enabled() is True


def test_the_read_log_is_written_only_while_developer_mode_is_on(tmp_path):
    with _client(_app(tmp_path)) as client:
        assert client.get("/api/developer").json() == {"enabled": False}
        READS.info("before")
        assert not (tmp_path / LOG).exists()
        assert client.put("/api/developer", json={"enabled": True}).json() == {"enabled": True}
        READS.info("while on")
        client.put("/api/developer", json={"enabled": False})
        READS.info("after")
    text = (tmp_path / LOG).read_text(encoding="utf-8")
    assert "while on" in text and "before" not in text and "after" not in text


def test_a_saved_developer_mode_starts_the_log_with_the_app(tmp_path):
    DeveloperConfig(tmp_path / "developer.json").save(True)
    with _client(_app(tmp_path)):
        READS.info("at start")
    READS.info("after stop")
    text = (tmp_path / LOG).read_text(encoding="utf-8")
    assert "at start" in text and "after stop" not in text


def _source(developer):
    grabber, lines = Grabber(), []
    engine = Engine("Hello there.")
    source = OcrSource(grabber, Registry({"windows": engine, "rapidocr": engine}), lambda *a: lines.append(a), developer=developer)
    source.configure([SUB], poll_ms=100, stable_ms=200)
    _settle(source, grabber, 120, 0.0)
    return lines


def test_the_source_passes_confidence_and_quality_on_only_in_developer_mode():
    assert _source(lambda: False) == [("Hello there.", True, "Subtitle")]
    assert _source(lambda: True) == [("Hello there.", True, "Subtitle", ReadingInfo(confidence=1.0, quality=1.0))]


def test_the_pipeline_puts_the_reading_info_on_the_subtitle():
    events = []

    class Speech:
        def enqueue(self, text):
            pass

    class Translator:
        def translate(self, text, recent):
            return "Xin chào."

    Pipeline(Translator(), Speech(), events.append, {}, 3).process("Hello.", info=ReadingInfo(0.97, 0.5))
    assert events[0].info == ReadingInfo(0.97, 0.5)


def _event(info, english="Hello.", vietnamese="Xin chào."):
    return SubtitleEvent(english, vietnamese, spoken=True, source="Subtitle", info=info)


def test_the_overlay_rows_hold_english_vietnamese_and_the_scores_there_are():
    assert overlay_rows(_event(ReadingInfo(0.97, 0.5))) == ["Hello.", "Xin chào.", "Độ tự tin 0.97 · Điểm từ điển 0.50"]
    assert overlay_rows(_event(ReadingInfo(None, 1.0))) == ["Hello.", "Xin chào.", "Điểm từ điển 1.00"]
    assert overlay_rows(_event(None)) == ["Hello.", "Xin chào."]
    assert overlay_rows(_event(None, "Chào.", "Chào.")) == ["Chào."]  # a read-only language


def test_the_longer_text_is_shown_while_speech_still_matches_the_vietnamese_line():
    model = OverlayModel()
    model.add("Subtitle", "Xin chào.", 40, 0.0, spoken=True, shown="Hello.\u2028Xin chào.")
    model.speech_started("Xin chào.", 1.0, 0.1)
    model.speech_finished("Xin chào.", 1.1)
    assert [row.text for row in model.frame(1.2)["Subtitle"]] == ["Hello.\u2028Xin chào."]
    assert model.frame(10.0) == {}  # the report matched, so it did not wait for one forever


def test_a_line_separator_starts_a_new_row_without_a_blank_one():
    assert LineRenderer(Style()).wrap("Hello.\u2028Xin chào.", 800) == ["Hello.", "Xin chào."]
