"""Every OCR read is written down, so a wrong line can be traced to the reads that made it."""

import logging

from lumi.ocr.engines import RapidOcr
from lumi.ocr.readings.read_log import READS, log_reads_to
from tests.test_ocr_engines import FakeRecognizer, two_line_picture
from tests.test_ocr_source import _settle, make


def test_each_read_is_logged_with_its_quality_and_what_happened_to_it(caplog):
    source, grabber, engine, _ = make(text="Hello there.")
    with caplog.at_level(logging.INFO, READS.name):
        now = _settle(source, grabber, 120, 0.0)
        _settle(source, grabber, 200, now)  # the picture changed, the text did not
        engine.text = "Xqzv brrk"
        _settle(source, grabber, 40, now + 1.0)
    messages = [r.getMessage() for r in caplog.records if r.name == READS.name]
    assert messages == [
        "Subtitle: new quality=1.00 'Hello there.'",
        "Subtitle: repeat quality=1.00 'Hello there.'",
        "Subtitle: noise quality=0.00 'Xqzv brrk'",
        "Subtitle: empty",
    ]


def test_rapidocr_logs_the_confidence_of_each_line(caplog):
    class Sure(FakeRecognizer):
        def read(self, rgb):
            return "Hello there", 0.87

    with caplog.at_level(logging.INFO, READS.name):
        RapidOcr(Sure({})).recognize(two_line_picture())
    assert "line score=0.87 'Hello there'" in [r.getMessage() for r in caplog.records]


def test_the_reads_go_to_a_file(tmp_path):
    handler = log_reads_to(tmp_path / "data" / "ocr_reads.log")
    try:
        READS.info("Subtitle: new quality=%.2f %r", 1.0, "Xin chào")
    finally:
        READS.removeHandler(handler)
        handler.close()
    assert "'Xin chào'" in (tmp_path / "data" / "ocr_reads.log").read_text(encoding="utf-8")
