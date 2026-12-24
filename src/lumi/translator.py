"""English -> Vietnamese translation behind one interface.

The first backend is a client for any OpenAI-compatible chat endpoint, which covers a local
LLM server, another machine and a cloud API with the same code.
"""

import re
import time
from typing import Protocol

import httpx


class TranslationError(RuntimeError):
    """The translation failed or returned nothing usable."""


class Translator(Protocol):
    def translate(
        self, text: str, glossary: dict[str, str], recent: list[tuple[str, str]]
    ) -> str:
        """Return the Vietnamese translation of ``text``; raise ``TranslationError`` on failure.

        ``recent`` holds the latest ``(english, vietnamese)`` pairs, oldest first.
        """
        ...


SYSTEM_PROMPT = (
    "You translate video game dialogue and on-screen text from English to natural Vietnamese. "
    "Keep the tone and register of the original (for example archaic or formal when the "
    "source is). Keep each paragraph (line break) of the source as its own paragraph. Reply with the Vietnamese translation only: no notes, quotes or explanations."
)


def relevant_glossary(text: str, glossary: dict[str, str]) -> dict[str, str]:
    """Return the glossary entries whose English term occurs in ``text`` as whole words."""
    found = {}
    for term, target in glossary.items():
        if re.search(rf"(?<!\w){re.escape(term)}(?!\w)", text, flags=re.IGNORECASE):
            found[term] = target
    return found


def build_messages(
    text: str, glossary: dict[str, str], recent: list[tuple[str, str]]
) -> list[dict[str, str]]:
    system = SYSTEM_PROMPT
    if "<keep>" in text:
        system += (
            " Text inside <keep>...</keep> is a name or term that must stay exactly as written: "
            "copy it, with its tags, unchanged into the translation; never translate or alter it."
        )
    terms = relevant_glossary(text, glossary)
    if terms:
        lines = "\n".join(f"- {en} -> {vi}" for en, vi in terms.items())
        system += f"\n\nGlossary (use these translations):\n{lines}"
    if recent:
        lines = "\n".join(f"EN: {en}\nVI: {vi}" for en, vi in recent)
        system += f"\n\nPrevious lines, for consistency of names and pronouns:\n{lines}"
    return [{"role": "system", "content": system}, {"role": "user", "content": f"Translate:\n{text}"}]


_REASONING = re.compile(r"<(think|thought|thinking)>.*?</\1>", re.DOTALL | re.IGNORECASE)
RETRYABLE_STATUS = frozenset({408, 429, 500, 502, 503, 504})
MAX_RETRY_WAIT_S = 5.0  # lines are translated one at a time, so a longer wait would stall every line behind


def strip_reasoning(content: str) -> str:
    """Drop ``<think>``/``<thought>`` blocks some models put in the answer."""
    return _REASONING.sub("", content).strip()


def _retry_after(response: httpx.Response) -> float | None:
    try:
        return max(0.0, float(response.headers["retry-after"]))
    except (KeyError, ValueError):
        return None


class OpenAICompatTranslator:
    """``retries`` extra attempts on timeouts, 429 and 5xx, waiting ``retry_delay`` seconds
    doubled each time (or the server's ``Retry-After``). A server that asks for more than
    ``MAX_RETRY_WAIT_S`` is not waited for: the request fails, so that another translator can
    take the line. ``extra_body`` is merged into the request for provider-specific parameters."""

    def __init__(
        self,
        base_url: str,
        model: str,
        api_key: str = "",
        timeout: float = 30.0,
        transport: httpx.BaseTransport | None = None,
        retries: int = 2,
        retry_delay: float = 0.5,
        extra_body: dict | None = None,
        sleep=time.sleep,
    ) -> None:
        self._url = base_url.rstrip("/") + "/chat/completions"
        self._model = model
        self._headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self._client = httpx.Client(timeout=timeout, transport=transport)
        self._retries = retries
        self._retry_delay = retry_delay
        self._extra_body = dict(extra_body or {})
        self._sleep = sleep

    def translate(
        self, text: str, glossary: dict[str, str], recent: list[tuple[str, str]]
    ) -> str:
        if not text.strip():
            raise TranslationError("There is no text to translate.")
        payload = {
            "model": self._model,
            "messages": build_messages(text, glossary, recent),
            "temperature": 0.2,
            "stream": False,
            **self._extra_body,
        }
        response = self._post_with_retry(payload)
        try:
            content = response.json()["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise TranslationError("The translator returned an unexpected response.") from exc
        content = strip_reasoning(content) if isinstance(content, str) else ""
        if not content:
            raise TranslationError("The translator returned an empty translation.")
        return content

    def _post_with_retry(self, payload: dict) -> httpx.Response:
        delay = self._retry_delay
        for attempt in range(self._retries + 1):
            last = attempt == self._retries
            try:
                response = self._client.post(self._url, json=payload, headers=self._headers)
            except httpx.TimeoutException as exc:
                if last:
                    raise TranslationError(f"The translator request failed: {exc}") from exc
                wait = delay
            except httpx.HTTPError as exc:
                raise TranslationError(f"The translator request failed: {exc}") from exc
            else:
                if response.status_code not in RETRYABLE_STATUS:
                    try:
                        response.raise_for_status()
                    except httpx.HTTPStatusError as exc:
                        raise TranslationError(f"The translator request failed: {exc}") from exc
                    return response
                asked = _retry_after(response)
                if last or (asked or 0) > MAX_RETRY_WAIT_S:
                    raise TranslationError(f"The translator request failed: HTTP {response.status_code}")
                wait = asked or delay
            self._sleep(wait)
            delay *= 2
        raise AssertionError("unreachable")
