import threading
import time

from lumi.events import SubtitleEvent
from lumi.pipeline import Pipeline
from lumi.translate.translator import TranslationError


class FakeTranslator:
    def __init__(self, fail_on=()):
        self.calls = []
        self.fail_on = set(fail_on)

    def translate(self, text, recent):
        self.calls.append((text, list(recent)))
        if text in self.fail_on:
            raise TranslationError("down")
        return f"VI({text})"


class FakeSpeech:
    def __init__(self):
        self.lines = []

    def enqueue(self, text):
        self.lines.append(text)


def subtitles(events):
    return [event for event in events if isinstance(event, SubtitleEvent)]


def make(translator=None, glossary=None, context_lines=2):
    translator = translator or FakeTranslator()
    speech, events = FakeSpeech(), []
    p = Pipeline(translator, speech, events.append, glossary=glossary or {}, context_lines=context_lines)
    return p, translator, speech, events


def test_translates_publishes_subtitle_and_queues_speech():
    p, translator, speech, events = make()
    p.process("Hello there.")
    assert events == [SubtitleEvent("Hello there.", "VI(Hello there.)", spoken=True, error=None)]
    assert speech.lines == ["VI(Hello there.)"]


def test_subtitle_is_published_before_speech_is_queued():
    order = []

    class Speech:
        def enqueue(self, text):
            order.append("speech")

    p = Pipeline(FakeTranslator(), Speech(), lambda e: order.append("subtitle"), glossary={}, context_lines=1)
    p.process("Hi.")
    assert order == ["subtitle", "speech"]


def test_translator_failure_shows_english_and_skips_speech():
    p, translator, speech, events = make(FakeTranslator(fail_on={"Hello."}))
    p.process("Hello.")
    assert speech.lines == []
    (event,) = events
    assert event.english == "Hello." and event.vietnamese == "" and not event.spoken
    assert "down" in event.error


def test_recent_context_is_limited_and_only_holds_successful_lines():
    p, translator, speech, events = make(FakeTranslator(fail_on={"two"}), context_lines=2)
    for text in ("one", "two", "three", "four"):
        p.process(text)
    assert translator.calls[0][1] == []
    assert translator.calls[2][1] == [("one", "VI(one)")]  # "two" failed: not in context
    assert translator.calls[3][1] == [("one", "VI(one)"), ("three", "VI(three)")]


def test_zero_context_lines_sends_no_context():
    p, translator, *_ = make(context_lines=0)
    p.process("a")
    p.process("b")
    assert translator.calls[1][1] == []


def test_glossary_terms_are_fixed_in_the_text_and_replaced_by_a_new_setup():
    p, translator, *_ = make(glossary={"x": "y"})
    p.process("a x b")
    p.configure(translator, {"k": "v"}, [], context_lines=2)
    p.process("a x k")
    assert translator.calls[0][0] == "a <keep>y</keep> b"
    assert translator.calls[1][0] == "a x <keep>v</keep>"


def test_blank_text_is_ignored():
    p, translator, speech, events = make()
    p.process("   \n")
    assert translator.calls == [] and events == [] and speech.lines == []


def test_submit_processes_in_order_on_a_worker_thread():
    p, translator, speech, events = make()
    p.start()
    for text in ("a", "b", "c"):
        p.submit(text)
    deadline = time.monotonic() + 3
    while len(subtitles(events)) < 3 and time.monotonic() < deadline:
        time.sleep(0.005)
    p.stop()
    assert [e.english for e in subtitles(events)] == ["a", "b", "c"]


def test_subtitle_only_lines_are_not_spoken():
    p, translator, speech, events = make()
    p.process("Read me.", speak=False, source="Notes")
    assert speech.lines == []
    (event,) = events
    assert event.vietnamese == "VI(Read me.)" and event.spoken is False and event.error is None
    assert event.source == "Notes"


def test_never_translate_terms_are_kept_through_the_translator():
    class Echo:
        def translate(self, text, recent):
            return text.replace("Ask", "Hỏi")  # keeps the <keep> tags, like a good model

    speech, events = FakeSpeech(), []
    p = Pipeline(Echo(), speech, events.append, glossary={}, context_lines=1, never_translate=["Lumi"])
    p.process("Ask Lumi.")
    assert events[0].vietnamese == "Hỏi Lumi." and speech.lines == ["Hỏi Lumi."]


def test_configure_swaps_translator_glossary_terms_and_forgets_context():
    p, first, speech, events = make()
    p.process("One.")
    second = FakeTranslator()
    p.configure(translator=second, glossary={"g": "h"}, never_translate=[], context_lines=1)
    p.process("Two g.")
    (call,) = second.calls
    assert call == ("Two <keep>h</keep>.", [])  # new translator, new glossary, no old context
    assert first.calls[0][0] == "One."


def test_submitted_lines_carry_speak_and_source_to_the_worker():
    p, translator, speech, events = make()
    p.start()
    try:
        p.submit("A line.", speak=False, source="Chat")
        for _ in range(100):
            if subtitles(events):
                break
            time.sleep(0.02)
    finally:
        p.stop()
    assert subtitles(events)[0].source == "Chat" and subtitles(events)[0].spoken is False


def test_clearing_drops_queued_lines_and_the_one_being_translated():
    started, release = threading.Event(), threading.Event()

    class Slow(FakeTranslator):
        def translate(self, text, recent):
            if text == "Old one.":
                started.set()
                release.wait(3)
            return super().translate(text, recent)

    p, translator, speech, events = make(Slow())
    p.start()
    p.submit("Old one.")
    p.submit("Old two.")
    assert started.wait(3)
    p.clear()
    p.submit("New.")
    release.set()
    p.stop()
    assert [e.english for e in subtitles(events)] == ["New."]
    assert speech.lines == ["VI(New.)"]
    assert [text for text, _ in translator.calls] == ["Old one.", "New."]
