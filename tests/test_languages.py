import pytest

from lumi.languages import LANGUAGES, clean_english, get_language
from lumi.ocr.engines import EngineRegistry, OcrUnavailableError, RapidOcr
from lumi.pipeline import Pipeline
from lumi.profiles import ProfileError, profile_from_data
from tests.test_ocr_source import SUB, Engine, Grabber, Registry, _settle
from lumi.screen.ocr_source import OcrSource


def test_only_english_and_vietnamese_are_offered_and_only_english_is_translated():
    assert list(LANGUAGES) == ["en", "vi"]
    assert get_language("en").translate and not get_language("vi").translate


@pytest.mark.parametrize(
    "raw, fixed",
    [
        ("Thé call of grace", "The call of grace"),
        ("Où est Zoë?", "Ou est Zoe?"),
        ("| am here", "I am here"),
        ("l think so", "I think so"),
        ("I'll go", "I'll go"),
        ("w0rld and he1lo", "world and hello"),
        ("HP100 and 4K", "HP100 and 4K"),
        ("Hello there.", "Hello there."),
    ],
)
def test_english_cleaning_fixes_only_near_certain_mistakes(raw, fixed):
    assert clean_english(raw) == fixed


def test_protected_words_keep_their_accents():
    assert clean_english("Léon met Thé", keep=["Léon"]) == "Léon met The"
    assert clean_english("léon", keep=["Léon Blanc"]) == "léon"


def test_vietnamese_text_is_left_alone():
    text = "Tiếng Việt có dấu, ơ ư ạ."
    assert get_language("vi").clean(text, []) == text


def test_the_ocr_source_cleans_with_the_profile_language_and_keeps_protected_words():
    grabber, engine, lines = Grabber(), Engine("Thé Léon speaks."), []
    source = OcrSource(grabber, Registry({"windows": engine, "rapidocr": engine}), lambda *a: lines.append(a))
    source.configure([SUB], 100, 200, 100, "en", ["Léon"])
    _settle(source, grabber, 120, 0.0)
    assert lines[0][0] == "The Léon speaks."


def test_the_ocr_source_asks_the_registry_for_the_profile_language():
    asked = []

    class Spy(Registry):
        def get(self, name, language="en"):
            asked.append(language)
            return super().get(name, language)

    grabber, engine = Grabber(), Engine("Xin chào các bạn.")
    source = OcrSource(grabber, Spy({"windows": engine, "rapidocr": engine}), lambda *a: None)
    source.configure([SUB], 100, 200, 100, "vi", [])
    _settle(source, grabber, 120, 0.0)
    assert set(asked) == {"vi"}


def test_a_vietnamese_profile_reads_with_vietocr_whatever_the_region_says():
    assert get_language("vi").engine("rapidocr") == get_language("vi").engine("windows") == "vietocr"
    assert get_language("en").engine("windows") == "windows"
    grabber, engine, lines = Grabber(), Engine("Xin chào các bạn."), []
    source = OcrSource(grabber, Registry({"vietocr": engine}), lambda *a: lines.append(a))
    source.configure([SUB], 100, 200, 100, "vi", [])
    _settle(source, grabber, 120, 0.0)
    assert [line[0] for line in lines] == ["Xin chào các bạn."]


def test_the_registry_builds_one_engine_per_language():
    made = []
    registry = EngineRegistry({"windows": lambda language="en": made.append(language) or object()})
    first, again, other = registry.get("windows"), registry.get("windows", "en"), registry.get("windows", "vi")
    assert first is again and first is not other and made == ["en", "vi"]


def test_rapidocr_reads_english_only():
    with pytest.raises(OcrUnavailableError, match="English only"):
        RapidOcr(object(), language="vi")


def test_a_profile_has_a_source_language_defaulting_to_english():
    assert profile_from_data({"name": "x"}, "a").source_language == "en"
    assert profile_from_data({"name": "x", "source_language": "vi"}, "a").source_language == "vi"
    with pytest.raises(ProfileError):
        profile_from_data({"name": "x", "source_language": "xx"}, "a")


def test_a_read_only_language_is_published_and_spoken_without_translating():
    class Boom:
        def translate(self, *a):
            raise AssertionError("must not translate")

    events, spoken = [], []

    class Speech:
        def enqueue(self, text):
            spoken.append(text)

    pipeline = Pipeline(Boom(), Speech(), events.append, {}, 3, translate=False)
    pipeline.process("Xin chào các bạn.")
    assert spoken == ["Xin chào các bạn."] and events[0].vietnamese == "Xin chào các bạn." and events[0].spoken
    pipeline.process("Chỉ phụ đề.", speak=False)
    assert spoken == ["Xin chào các bạn."]
