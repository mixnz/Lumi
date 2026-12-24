import numpy as np
import pytest

from lumi.ocr.engines import (
    EngineRegistry,
    OcrUnavailableError,
    clean_text,
)


class FakeEngine:
    def __init__(self, name):
        self.name = name


def test_clean_text_collapses_whitespace_and_trims():
    assert clean_text("  Hello  world\t!  ") == "Hello world !"
    assert clean_text("") == ""
    assert clean_text(" \n ") == ""


def test_registry_creates_each_engine_once_and_reuses_it():
    made = []

    def factory():
        made.append(1)
        return FakeEngine("windows")

    registry = EngineRegistry({"windows": factory})
    assert registry.get("windows") is registry.get("windows")
    assert len(made) == 1


def test_registry_rejects_unknown_names():
    with pytest.raises(KeyError):
        EngineRegistry({}).get("windows")


def test_registry_does_not_cache_a_failed_creation():
    calls = {"n": 0}

    def factory():
        calls["n"] += 1
        if calls["n"] == 1:
            raise OcrUnavailableError("language pack missing")
        return FakeEngine("windows")

    registry = EngineRegistry({"windows": factory})
    with pytest.raises(OcrUnavailableError):
        registry.get("windows")
    assert registry.get("windows").name == "windows"


def test_registry_reports_availability_without_creating_engines():
    registry = EngineRegistry(
        {"windows": lambda: FakeEngine("w"), "rapidocr": lambda: FakeEngine("r")},
        availability={"windows": lambda: True, "rapidocr": lambda: False},
    )
    assert registry.available() == {"windows": True, "rapidocr": False}


def test_default_registry_knows_every_engine():
    registry = EngineRegistry.default()
    assert set(registry.available()) == {"windows", "rapidocr", "vietocr"}


class FakeRecognizer:
    """Stands in for the recognition model: answers by the width of the crop it is given."""

    def __init__(self, answers):
        self.answers = answers  # width -> (text, score)
        self.calls = 0

    def read(self, image):
        self.calls += 1
        return self.answers.get(image.shape[1], ("", 0.0))


def two_line_picture(second_top=130):
    from PIL import Image, ImageDraw, ImageFont

    try:
        font = ImageFont.truetype("arial.ttf", 48)
    except OSError:
        font = ImageFont.load_default(size=48)
    img = Image.new("RGB", (1200, 260), (40, 70, 50))
    draw = ImageDraw.Draw(img)
    draw.text((90, 30), "Stay low and keep moving toward the point.", fill=(240, 236, 220), font=font)
    draw.text((90, second_top), "Watch your flank, it is risky.", fill=(240, 236, 220), font=font)
    return np.array(img)


def read_two_lines(second_top):
    from lumi.ocr.engines import RapidOcr
    from lumi.ocr.image.locate import find_lines

    picture = two_line_picture(second_top)
    lines = find_lines(picture)
    answers = {}
    for index, candidates in enumerate(lines):
        for x0, x1, _, _ in candidates:
            answers[x1 - x0] = (f"line {index}", 0.99)
    engine = RapidOcr(FakeRecognizer(answers))
    return engine.recognize(picture)


def test_rapidocr_joins_close_lines_with_a_space():
    assert read_two_lines(95) == "line 0 line 1"


def test_rapidocr_starts_a_new_paragraph_after_a_wide_gap():
    assert read_two_lines(170) == "line 0\nline 1"


def test_rapidocr_keeps_the_longest_confident_reading_of_a_line():
    from lumi.ocr.engines import RapidOcr
    from lumi.ocr.image.locate import find_lines

    picture = two_line_picture()
    candidates = find_lines(picture)[0]
    widths = sorted({x1 - x0 for x0, x1, _, _ in candidates})
    answers = {width: ("cut off", 0.99) for width in widths}
    answers[widths[-1]] = ("The whole sentence", 0.97)  # longer text beats a short, surer one
    engine = RapidOcr(FakeRecognizer(answers))
    assert engine.recognize(picture).startswith("The whole sentence")


def test_rapidocr_drops_doubtful_readings():
    from lumi.ocr.engines import RapidOcr
    from lumi.ocr.image.locate import find_lines

    picture = two_line_picture()
    answers = {x1 - x0: ("noise", 0.3) for candidates in find_lines(picture) for x0, x1, _, _ in candidates}
    assert RapidOcr(FakeRecognizer(answers)).recognize(picture) == ""


def test_rapidocr_drops_confident_but_invented_text():
    from lumi.ocr.engines import RapidOcr
    from lumi.ocr.image.locate import find_lines

    picture = two_line_picture()
    answers = {x1 - x0: ("_1xiciaxicxxicavcstcxxastoxy", 0.95) for candidates in find_lines(picture) for x0, x1, _, _ in candidates}
    assert RapidOcr(FakeRecognizer(answers)).recognize(picture) == ""


def test_rapidocr_does_not_call_the_library_when_there_is_no_text():
    from lumi.ocr.engines import RapidOcr

    recognizer = FakeRecognizer({})
    assert RapidOcr(recognizer).recognize(np.full((120, 900, 3), 90, dtype=np.uint8)) == ""
    assert recognizer.calls == 0


def test_rapidocr_without_its_component_is_unavailable(monkeypatch):
    from lumi import components
    from lumi.ocr.engines import RapidOcr

    monkeypatch.delenv("LUMI_OCR_MODEL", raising=False)
    components.configure(None)
    with pytest.raises(OcrUnavailableError, match="component"):
        RapidOcr()
    assert EngineRegistry.default().available()["rapidocr"] is False
