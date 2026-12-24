import pytest

from lumi.translate.glossary import GlossaryError, validate_glossary


@pytest.mark.parametrize("bad", [[], "x", {"a": 1}, {1: "a"}, {"": "a"}, {"a": " "}])
def test_invalid_glossaries_are_rejected(bad):
    with pytest.raises(GlossaryError):
        validate_glossary(bad)


def test_terms_and_targets_are_trimmed():
    assert validate_glossary({" a ": " b "}) == {"a": "b"}
