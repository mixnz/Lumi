import pytest

from lumi.protect import find_terms, restore_terms, translate_keeping
from lumi.translator import TranslationError, build_messages


class Fake:
    """Returns ``answer(text)`` and records the texts it was asked to translate."""

    def __init__(self, answer):
        self.answer, self.calls = answer, []

    def translate(self, text, glossary, recent):
        self.calls.append((text, dict(glossary)))
        result = self.answer(text)
        if isinstance(result, Exception):
            raise result
        return result


def test_find_terms_whole_words_longest_first_case_preserved():
    parts = find_terms("Ask lumi about Lumi Labs, not Lumina.", ["Lumi", "Lumi Labs"])
    kept = [result for result, _ in parts if result is not None]
    assert kept == ["lumi", "Lumi Labs"]  # source casing kept; "Lumina" is not a match
    assert "".join(piece for _, piece in parts) == "Ask lumi about Lumi Labs, not Lumina."


def test_glossary_terms_give_their_fixed_wording_and_never_translate_wins():
    parts = find_terms("Cross the Old Bridge with Lumi.", ["Lumi"], {"old bridge": "Cầu Cũ", "Lumi": "Ánh Sáng"})
    assert [r for r, _ in parts if r is not None] == ["Cầu Cũ", "Lumi"]


def test_text_without_terms_is_translated_as_is():
    fake = Fake(lambda t: "Xin chào.")
    assert translate_keeping(fake, "Hello.", ["Lumi"], {}, []) == "Xin chào."
    assert [c[0] for c in fake.calls] == ["Hello."]


def test_tags_are_removed_and_terms_kept():
    fake = Fake(lambda t: "Hỏi <keep>Lumi</keep> về chiếc chìa khóa.")
    out = translate_keeping(fake, "Ask Lumi about the key.", ["Lumi"], {}, [])
    assert out == "Hỏi Lumi về chiếc chìa khóa."
    assert fake.calls[0][0] == "Ask <keep>Lumi</keep> about the key."


def test_untagged_but_verbatim_term_is_accepted():
    fake = Fake(lambda t: "Hỏi Lumi về chiếc chìa khóa.")
    assert translate_keeping(fake, "Ask Lumi about the key.", ["Lumi"], {}, []) == "Hỏi Lumi về chiếc chìa khóa."
    assert len(fake.calls) == 1


def test_a_translated_term_falls_back_to_piecewise_translation():
    def answer(text):
        if "<keep>" in text:
            return "Hỏi <keep>Ánh Sáng</keep> về chiếc chìa khóa."  # the model translated the term
        return {"Ask": "Hỏi", "about the key.": "về chiếc chìa khóa."}[text.strip()]

    fake = Fake(answer)
    out = translate_keeping(fake, "Ask Lumi about the key.", ["Lumi"], {}, [])
    assert out == "Hỏi Lumi về chiếc chìa khóa."
    assert [c[0] for c in fake.calls[1:]] == ["Ask", "about the key."]


def test_a_missing_term_falls_back_to_piecewise_translation():
    fake = Fake(lambda t: "Hỏi về chiếc chìa khóa." if "<keep>" in t else "x")
    out = translate_keeping(fake, "Ask Lumi about the key.", ["Lumi"], {}, [])
    assert "Lumi" in out


def test_every_occurrence_must_survive():
    fake = Fake(lambda t: "<keep>Lumi</keep> gặp bạn." if "<keep>" in t else "y")
    out = translate_keeping(fake, "Lumi met Lumi.", ["Lumi"], {}, [])
    assert out.count("Lumi") == 2


def test_text_that_is_only_a_term_needs_no_translation():
    fake = Fake(lambda t: pytest.fail("must not be called"))
    assert translate_keeping(fake, "Lumi!", ["Lumi"], {}, []) == "Lumi!"


def test_glossary_terms_always_come_out_as_the_configured_wording():
    fake = Fake(lambda t: "Hãy băng qua <keep>Cầu Cũ</keep> nào.")
    out = translate_keeping(fake, "Cross the Old Bridge.", [], {"Old Bridge": "Cầu Cũ"}, [])
    assert out == "Hãy băng qua Cầu Cũ nào."
    assert fake.calls[0] == ("Cross the <keep>Cầu Cũ</keep>.", {})


def test_a_model_that_rewords_a_glossary_term_is_overruled():
    def answer(text):
        if "<keep>" in text:
            return "Hãy băng qua cây cầu cổ nào."  # ignored the fixed wording
        return {"Cross the": "Hãy băng qua", "now.": "nào."}[text.strip()]

    out = translate_keeping(Fake(answer), "Cross the Old Bridge now.", [], {"Old Bridge": "Cầu Cũ"}, [])
    assert out == "Hãy băng qua Cầu Cũ nào."


def test_text_that_is_only_a_glossary_term_is_replaced_without_a_call():
    fake = Fake(lambda t: pytest.fail("must not be called"))
    assert translate_keeping(fake, "Old Bridge!", [], {"Old Bridge": "Cầu Cũ"}, []) == "Cầu Cũ!"


def test_translation_errors_propagate():
    fake = Fake(lambda t: TranslationError("down"))
    with pytest.raises(TranslationError):
        translate_keeping(fake, "Ask Lumi.", ["Lumi"], {}, [])


def test_restore_terms_rules():
    assert restore_terms("a <keep>X</keep> b", ["X"]) == "a X b"
    assert restore_terms("a X b", ["X"]) == "a X b"
    assert restore_terms("a <keep>Y</keep> b", ["X"]) is None
    assert restore_terms("a <keep>X</keep> b", ["X", "X"]) is None


def test_prompt_mentions_keep_tags_only_when_present():
    with_tags = build_messages("Ask <keep>Lumi</keep>.", {}, [])[0]["content"]
    without = build_messages("Ask Lumi.", {}, [])[0]["content"]
    assert "<keep>" in with_tags and "<keep>" not in without
