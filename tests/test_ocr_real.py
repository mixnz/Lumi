"""Real OCR engines on a rendered subtitle. Run with: pytest -m slow"""

import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from lumi.ocr.engines import EngineRegistry, OcrUnavailableError

pytestmark = pytest.mark.slow


@pytest.fixture(autouse=True)
def recognition_model(monkeypatch):
    """The RapidOCR engine needs the recognition model; use the one that ships with the library if present."""
    import importlib.util
    from pathlib import Path

    spec = importlib.util.find_spec("rapidocr")
    model = Path(spec.origin).parent / "models" / "PP-OCRv6_rec_small.onnx" if spec and spec.origin else None
    if model is not None and model.exists():
        monkeypatch.setenv("LUMI_OCR_MODEL", str(model))

TEXT = "The road ahead is long, traveller."


def subtitle_image(background=(30, 60, 40)):
    try:
        font = ImageFont.truetype("georgia.ttf", 44)
    except OSError:
        font = ImageFont.load_default(size=44)
    img = Image.new("RGB", (1400, 110), background)
    ImageDraw.Draw(img).text((40, 25), TEXT, fill=(238, 232, 215), font=font)
    return np.array(img)


@pytest.mark.parametrize("name", ["windows", "rapidocr"])
@pytest.mark.parametrize("background", [(30, 60, 40), (200, 120, 30)])
def test_engine_reads_a_rendered_subtitle(name, background):
    registry = EngineRegistry.default()
    try:
        engine = registry.get(name)
    except OcrUnavailableError as exc:
        pytest.skip(str(exc))
    text = engine.recognize(subtitle_image(background))
    assert text.lower().replace(" ", "").startswith("theroadaheadislong"), text


def test_rapidocr_reads_two_lines_and_ignores_an_empty_picture():
    engine = EngineRegistry.default().get("rapidocr")
    try:
        font = ImageFont.truetype("georgia.ttf", 60)
    except OSError:
        font = ImageFont.load_default(size=60)
    img = Image.new("RGB", (2400, 300), (200, 170, 110))
    draw = ImageDraw.Draw(img)
    draw.text((100, 30), "Stay low and keep moving forward.", fill=(255, 255, 250), font=font)
    draw.text((100, 150), "Watch your flank, it is risky.", fill=(255, 255, 250), font=font)
    text = engine.recognize(np.array(img)).lower().replace(" ", "")
    assert text.startswith("staylowandkeepmovingforward") and text.endswith("itisrisky."), text
    assert engine.recognize(np.full((300, 2400, 3), 120, dtype=np.uint8)) == ""


def test_recognizer_reads_a_rendered_line_and_gives_a_confidence():
    from lumi.ocr.engines.model_files import ocr_model_path
    from lumi.ocr.engines.rapidocr_model import LineRecognizer

    model = ocr_model_path()
    if model is None:
        pytest.skip("no recognition model")
    text, score = LineRecognizer(model).read(subtitle_image()[10:100])
    assert text.lower().replace(" ", "").startswith("theroadaheadislong"), text
    assert score > 0.9
    assert LineRecognizer(model).read(np.zeros((1, 1, 3), dtype=np.uint8)) == ("", 0.0)
