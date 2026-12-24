import numpy as np
import pytest
from PIL import Image, ImageDraw, ImageFont

from lumi import components
from lumi.ocr.engines.model_files import ocr_vi_model_dir
from lumi.ocr.engines import located_lines
from lumi.ocr.engines import EngineRegistry, OcrUnavailableError, VietOcr
from lumi.ocr.engines.vietocr_model import MAX_STEPS, VietLineRecognizer, line_tensor
from lumi.ocr.engines import model_files

CHARACTERS = "abc"  # token ids 4, 5, 6 ("0 pad, 1 start, 2 end, 3 mask" come first)


class Encoder:
    def __init__(self):
        self.shapes = []

    def run(self, _outputs, feed):
        self.shapes.append(feed["image"].shape)
        return [np.zeros((1, 4), np.float32), np.zeros((3, 1, 8), np.float32)]


class Decoder:
    """Answers with the given (token, probability) pairs, one per step; the last one repeats."""

    def __init__(self, *steps):
        self.steps, self.tokens = steps, []

    def run(self, _outputs, feed):
        self.tokens.append(int(feed["token"][0]))
        token, probability = self.steps[min(len(self.tokens), len(self.steps)) - 1]
        probabilities = np.full(7, (1 - probability) / 6)
        probabilities[token] = probability
        return [np.log(probabilities)[None, :].astype(np.float32), feed["hidden"]]


def line(width=100, height=32):
    return np.zeros((height, width, 3), np.uint8)


@pytest.mark.parametrize("size, width", [((100, 32), 100), ((101, 32), 110), ((200, 64), 100), ((5, 32), 32), ((4000, 32), 512)])
def test_a_line_is_scaled_to_height_32_with_a_width_in_tens_between_32_and_512(size, width):
    tensor = line_tensor(line(*size))
    assert tensor.shape == (1, 3, 32, width) and tensor.dtype == np.float32


def test_pixel_values_are_scaled_to_0_1():
    tensor = line_tensor(np.full((32, 100, 3), 255, np.uint8))
    assert tensor.min() == tensor.max() == 1.0


def test_tokens_are_decoded_until_the_end_token_and_each_is_fed_back():
    decoder = Decoder((4, 0.9), (6, 0.7), (2, 0.5))
    text, confidence = VietLineRecognizer(Encoder(), decoder, CHARACTERS).read(line())
    assert text == "ac"
    assert confidence == pytest.approx(0.8)  # the mean over the characters, the end token not counted
    assert decoder.tokens == [1, 4, 6]


def test_a_line_that_ends_at_once_is_empty():
    assert VietLineRecognizer(Encoder(), Decoder((2, 0.9)), CHARACTERS).read(line()) == ("", 0.0)


def test_a_model_that_never_ends_stops_after_the_step_limit():
    text, _ = VietLineRecognizer(Encoder(), Decoder((4, 0.9)), CHARACTERS).read(line())
    assert len(text) == MAX_STEPS


def test_special_tokens_other_than_the_end_are_not_text():
    text, confidence = VietLineRecognizer(Encoder(), Decoder((3, 0.9), (5, 0.6), (2, 0.9)), CHARACTERS).read(line())
    assert text == "b" and confidence == pytest.approx(0.6)


def test_an_image_too_small_to_hold_text_is_not_read():
    encoder = Encoder()
    assert VietLineRecognizer(encoder, Decoder((4, 0.9)), CHARACTERS).read(line(1, 1)) == ("", 0.0)
    assert encoder.shapes == []


def test_the_engine_reads_vietnamese_only():
    assert VietOcr(object(), language="vi").name == "vietocr"
    assert VietOcr(object(), language="vi").keep_confidence == 0.6
    with pytest.raises(OcrUnavailableError, match="Vietnamese only"):
        VietOcr(object())


def test_without_the_model_files_the_engine_is_unavailable(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_OCR_VI_MODEL", str(tmp_path))  # an empty folder
    assert ocr_vi_model_dir() is None
    assert EngineRegistry.default().available()["vietocr"] is False
    with pytest.raises(OcrUnavailableError, match="model"):
        VietOcr(language="vi")


def test_the_model_folder_needs_both_files(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_OCR_VI_MODEL", str(tmp_path))
    (tmp_path / "encoder.onnx").write_bytes(b"x")
    assert ocr_vi_model_dir() is None
    (tmp_path / "decoder.onnx").write_bytes(b"x")
    assert ocr_vi_model_dir() == tmp_path


def words(width, height=32, gap=None):
    """A striped "text" image, ``width`` x ``height``, with a blank ``gap`` of columns."""
    image = np.zeros((height, width, 3), np.uint8)
    image[:, ::4] = 255
    if gap:
        image[:, gap[0]:gap[1]] = 0
    return image


def test_a_line_too_long_for_the_model_is_split_at_a_word_gap_and_read_in_parts():
    encoder = Encoder()
    decoder = Decoder((4, 0.9), (2, 0.9), (5, 0.6), (6, 0.6), (2, 0.9))
    text, confidence = VietLineRecognizer(encoder, decoder, CHARACTERS).read(words(800, gap=(440, 460)))
    assert text == "a bc"
    assert confidence == pytest.approx(0.6)  # the weakest part: junk at one end must not hide behind a long good rest
    first, second = (shape[3] for shape in encoder.shapes)
    assert 440 <= first <= 460 and first + second == pytest.approx(800, abs=20)


def test_a_line_under_the_split_limit_is_read_whole():
    encoder = Encoder()
    VietLineRecognizer(encoder, Decoder((4, 0.9), (2, 0.9)), CHARACTERS).read(words(440))
    assert len(encoder.shapes) == 1


@pytest.mark.slow
@pytest.mark.skipif(ocr_vi_model_dir() is None, reason="set LUMI_OCR_VI_MODEL to the exported model")
@pytest.mark.parametrize("sentence", ["Đường đến lâu đài rất nguy hiểm.",
                                      "Và kẻ đầu tiên phải rời bỏ quê nhà, đi về phía bên kia màn sương dày đặc."])
def test_the_real_model_reads_a_rendered_vietnamese_subtitle(sentence):
    font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 40)
    image = Image.new("RGB", (int(font.getlength(sentence)) + 200, 140), (20, 22, 26))
    ImageDraw.Draw(image).text((100, 40), sentence, font=font, fill=(235, 232, 220))
    reading = VietOcr(language="vi").read(np.asarray(image))
    assert reading.text.rstrip(".") == sentence.rstrip(".")


@pytest.mark.slow
@pytest.mark.skipif(ocr_vi_model_dir() is None, reason="set LUMI_OCR_VI_MODEL to the exported model")
def test_the_real_model_reads_nothing_from_blank_and_textured_areas():
    engine = VietOcr(language="vi")
    noise = np.random.default_rng(1).integers(40, 200, (20, 120, 3), np.uint8)
    for image in (np.zeros((160, 900, 3), np.uint8), np.full((160, 900, 3), 255, np.uint8),
                  np.asarray(Image.fromarray(noise).resize((900, 160), Image.Resampling.BICUBIC))):
        assert engine.read(image).text == ""


def test_finding_the_model_also_activates_the_component_that_brings_onnx_runtime(monkeypatch, tmp_path):
    activated = []

    class Manager:
        def activate(self, component_id):
            activated.append(component_id)

    monkeypatch.setattr(components, "_manager", Manager())
    monkeypatch.setenv("LUMI_OCR_VI_MODEL", str(tmp_path))
    for name in ("encoder.onnx", "decoder.onnx"):
        (tmp_path / name).write_bytes(b"x")
    assert ocr_vi_model_dir() == tmp_path
    assert activated == ["ocr"]


def test_the_default_registry_builds_the_engine_for_a_vietnamese_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("LUMI_OCR_VI_MODEL", str(tmp_path))
    for name in ("encoder.onnx", "decoder.onnx"):
        (tmp_path / name).write_bytes(b"x")
    loaded = []
    monkeypatch.setattr(VietLineRecognizer, "load", classmethod(lambda cls, folder, threads=1: loaded.append(folder) or "model"))
    assert EngineRegistry.default().get("vietocr", "vi").name == "vietocr"
    assert loaded == [tmp_path]


def test_the_default_registry_refuses_rapidocr_for_vietnamese():
    with pytest.raises(OcrUnavailableError, match="English only"):
        EngineRegistry.default().get("rapidocr", "vi")


def test_without_the_variable_the_model_is_looked_for_beside_the_program(monkeypatch, tmp_path):
    monkeypatch.delenv("LUMI_OCR_VI_MODEL", raising=False)
    monkeypatch.setattr(model_files, "app_root", lambda: tmp_path)
    assert ocr_vi_model_dir() is None
    folder = tmp_path / "models" / "vietocr"
    folder.mkdir(parents=True)
    for name in ("encoder.onnx", "decoder.onnx"):
        (folder / name).write_bytes(b"x")
    assert ocr_vi_model_dir() == folder


def test_a_long_run_of_junk_does_not_push_out_the_line_that_was_read_well(monkeypatch):
    class ByWidth:
        def read_words(self, crop):
            text, score = ("trang " * 20, 0.25) if crop.shape[1] == 600 else ("Thành phố vĩ đại bị đập vỡ.", 0.82)
            return [(word, score) for word in text.split()], score

    monkeypatch.setattr(located_lines, "find_lines", lambda rgb: [[(0, 600, 0, 40), (100, 400, 0, 40)]])
    lines = VietOcr(ByWidth(), language="vi").read_lines(np.zeros((40, 600, 3), np.uint8))
    assert [line.text for line in lines] == ["Thành phố vĩ đại bị đập vỡ."]


class Margin:
    """Reads a word out of the background beside the text until the margin is cut off."""

    def __init__(self, side, doubt=0.18):
        self.side, self.doubt = side, doubt

    def read_words(self, crop):
        words = [("Và", 0.7), ("Ngài", 0.8), ("Minh", 0.9)]
        if crop.shape[1] == 600:
            edge = ("Viên", self.doubt)
            words = [edge, *words] if self.side == "left" else [*words, edge]
        return words, 0.8


@pytest.mark.parametrize("side", ["left", "right"])
def test_a_word_read_from_the_margin_of_the_box_is_dropped(side):
    engine = VietOcr(Margin(side), language="vi")
    assert engine._read_line(np.zeros((73, 600, 3), np.uint8))[0] == "Và Ngài Minh"


def test_a_doubtful_first_word_that_is_still_there_without_the_margin_stays():
    class Faint:
        def read_words(self, crop):
            return [("Lìa", 0.2), ("đời", 0.9)], 0.7

    assert VietOcr(Faint(), language="vi")._read_line(np.zeros((73, 600, 3), np.uint8))[0] == "Lìa đời"


def test_an_end_that_touches_the_region_edge_has_no_margin_to_cut(monkeypatch):
    monkeypatch.setattr(located_lines, "find_lines", lambda rgb: [[(0, 600, 0, 73)]])  # both ends on the region's edge
    lines = VietOcr(Margin("left"), language="vi").read_lines(np.zeros((73, 600, 3), np.uint8))
    assert [line.text for line in lines] == ["Viên Và Ngài Minh"]  # it may be real text: keep it
