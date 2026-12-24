import json

import httpx
import pytest

from lumi.translator import (
    OpenAICompatTranslator,
    TranslationError,
    build_messages,
    relevant_glossary,
)


def _client(handler, **kw):
    return OpenAICompatTranslator(
        base_url="http://llm.test/v1",
        model="m",
        api_key=kw.pop("api_key", ""),
        timeout=5,
        transport=httpx.MockTransport(handler),
        retries=0,
    )


def _ok(content):
    return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})


def test_relevant_glossary_matches_whole_words_case_insensitive():
    glossary = {"Lantern": "Đèn", "Old Lantern": "Đèn Cũ", "Gem": "Ngọc"}
    found = relevant_glossary("rest at the old lantern now", glossary)
    assert found == {"Lantern": "Đèn", "Old Lantern": "Đèn Cũ"}
    assert relevant_glossary("Gems fall", glossary) == {}  # "Gems" is not the word "Gem"


def test_build_messages_contains_text_glossary_and_context():
    msgs = build_messages(
        "Where is the Lantern?",
        {"Lantern": "Đèn", "Unused": "Không dùng"},
        [("Hello.", "Xin chào."), ("Who are you?", "Bạn là ai?")],
    )
    assert msgs[0]["role"] == "system"
    assert "Vietnamese" in msgs[0]["content"]
    assert "Unused" not in msgs[0]["content"]  # only terms present in the text are sent
    user = msgs[-1]
    assert user["role"] == "user" and user["content"].endswith("Where is the Lantern?")
    joined = " ".join(m["content"] for m in msgs)
    assert "Lantern" in joined and "Đèn" in joined
    assert "Who are you?" in joined and "Bạn là ai?" in joined


def test_build_messages_omits_empty_sections():
    msgs = build_messages("Hi", {}, [])
    assert [m["role"] for m in msgs] == ["system", "user"]
    assert "Glossary" not in msgs[0]["content"]


def test_translate_success_sends_model_and_auth():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return _ok("  Xin chào.  ")

    t = _client(handler, api_key="k")
    assert t.translate("Hello.", {}, []) == "Xin chào."
    assert seen["url"] == "http://llm.test/v1/chat/completions"
    assert seen["auth"] == "Bearer k"
    assert seen["body"]["model"] == "m"
    assert seen["body"]["messages"][-1]["content"].endswith("Hello.")


def test_no_auth_header_without_key():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        return _ok("x")

    _client(handler).translate("Hello.", {}, [])
    assert seen["auth"] is None


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500, text="boom"),
        httpx.Response(200, text="not json"),
        httpx.Response(200, json={"choices": []}),
        httpx.Response(200, json={"choices": [{"message": {"content": "   "}}]}),
    ],
)
def test_bad_responses_raise_translation_error(response):
    with pytest.raises(TranslationError):
        _client(lambda request: response).translate("Hello.", {}, [])


def test_timeout_and_connection_errors_raise_translation_error():
    def handler(request):
        raise httpx.ConnectTimeout("slow")

    with pytest.raises(TranslationError):
        _client(handler).translate("Hello.", {}, [])


@pytest.mark.parametrize(
    "raw",
    [
        "<think>plan the answer</think>\nXin chào.",
        "<thought>\nmulti\nline\n</thought>Xin chào.",
        "<THINK>x</THINK>  Xin chào.",
    ],
)
def test_reasoning_blocks_are_stripped(raw):
    assert _client(lambda r: _ok(raw)).translate("Hello.", {}, []) == "Xin chào."


def test_only_reasoning_is_an_empty_translation():
    with pytest.raises(TranslationError):
        _client(lambda r: _ok("<think>only thoughts</think>")).translate("Hello.", {}, [])


def _retrying(handler, **kw):
    sleeps = []
    client = OpenAICompatTranslator(
        "http://llm.test/v1", "m", timeout=5, transport=httpx.MockTransport(handler),
        retries=kw.get("retries", 2), retry_delay=0.5, sleep=sleeps.append,
    )
    return client, sleeps


def test_rate_limit_and_server_errors_are_retried_with_backoff():
    answers = iter([httpx.Response(429, text="slow down"), httpx.Response(503), _ok("Xin chào.")])
    client, sleeps = _retrying(lambda r: next(answers))
    assert client.translate("Hello.", {}, []) == "Xin chào."
    assert sleeps == [0.5, 1.0]


def test_retry_after_header_is_honoured():
    answers = iter([httpx.Response(429, headers={"retry-after": "2"}), _ok("ok")])
    client, sleeps = _retrying(lambda r: next(answers))
    client.translate("Hello.", {}, [])
    assert sleeps == [2.0]


def test_client_errors_are_not_retried():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(401, text="bad key")

    client, sleeps = _retrying(handler)
    with pytest.raises(TranslationError):
        client.translate("Hello.", {}, [])
    assert len(calls) == 1 and sleeps == []


def test_gives_up_after_the_retries_are_used():
    calls = []

    def handler(request):
        calls.append(1)
        return httpx.Response(500)

    client, _ = _retrying(handler, retries=2)
    with pytest.raises(TranslationError):
        client.translate("Hello.", {}, [])
    assert len(calls) == 3


def test_extra_body_is_merged_into_the_request():
    seen = {}

    def handler(request):
        seen["body"] = json.loads(request.content)
        return _ok("x")

    client = OpenAICompatTranslator(
        "http://llm.test/v1", "m", transport=httpx.MockTransport(handler),
        extra_body={"reasoning_effort": "none"},
    )
    client.translate("Hello.", {}, [])
    assert seen["body"]["reasoning_effort"] == "none"


def test_empty_text_is_rejected():
    with pytest.raises(TranslationError):
        _client(lambda r: _ok("x")).translate("   ", {}, [])


@pytest.mark.parametrize("asked", ["3600", "inf"])
def test_a_long_retry_after_fails_at_once_instead_of_blocking_the_pipeline(asked):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={"retry-after": asked})

    client, sleeps = _retrying(handler)
    with pytest.raises(TranslationError, match="429"):
        client.translate("Hello.", {}, [])
    assert sleeps == [] and len(calls) == 1
