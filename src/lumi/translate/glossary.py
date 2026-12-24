"""The glossary: English terms and the one Vietnamese wording each must always get."""


class GlossaryError(ValueError):
    """The submitted glossary is not usable."""


def validate_glossary(data: object) -> dict[str, str]:
    if not isinstance(data, dict):
        raise GlossaryError("The glossary must be a JSON object of term -> translation.")
    clean = {}
    for term, target in data.items():
        if not isinstance(term, str) or not isinstance(target, str):
            raise GlossaryError("Glossary terms and translations must be text.")
        term, target = term.strip(), target.strip()
        if not term or not target:
            raise GlossaryError("Glossary terms and translations must not be empty.")
        clean[term] = target
    return clean
