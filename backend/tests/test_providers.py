"""Provider adapters with mocked HTTP transports (fully offline)."""

import asyncio
import json

import httpx
import pytest

from app.config import Settings
from app.llm.base import (
    LLMConfigError,
    LLMMalformedError,
    LLMRateLimitError,
    LLMSafetyBlockError,
    LLMTimeoutError,
    LLMUnavailableError,
    parse_classification_text,
)
from app.llm.factory import build_provider
from app.llm.gemini_provider import GeminiProvider
from app.llm.generic_provider import GenericProvider
from app.llm.groq_provider import GroqProvider

CLASSIFY_JSON = json.dumps({"intent": "LEAVE_BALANCE", "leave_type_code": "SICK"})


def groq_ok(content: str):
    return httpx.Response(200, json={
        "choices": [{"finish_reason": "stop", "message": {"content": content}}]
    })


def make_groq(handler, sleeps=None, **overrides):
    async def fake_sleep(delay):
        if sleeps is not None:
            sleeps.append(delay)

    return GroqProvider(
        api_key="test-groq-key",
        model=overrides.pop("model", "openai/gpt-oss-20b"),
        transport=httpx.MockTransport(handler),
        sleep=fake_sleep,
        backoff_base=overrides.pop("backoff_base", 0),
        **overrides,
    )


def make_gemini(handler, sleeps=None, **overrides):
    async def fake_sleep(delay):
        if sleeps is not None:
            sleeps.append(delay)

    return GeminiProvider(
        api_key="test-gemini-key",
        model=overrides.pop("model", "gemini-4-hydrogen"),
        transport=httpx.MockTransport(handler),
        sleep=fake_sleep,
        backoff_base=overrides.pop("backoff_base", 0),
        **overrides,
    )


def test_groq_classify_success_and_request_shape():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return groq_ok(CLASSIFY_JSON)

    result = asyncio.run(make_groq(handler).classify_intent("my sick balance?"))
    assert result.intent.value == "LEAVE_BALANCE" and result.leave_type_code == "SICK"
    assert "api.groq.com/openai/v1/chat/completions" in seen["url"]
    assert seen["auth"] == "Bearer test-groq-key"
    assert seen["body"]["model"] == "openai/gpt-oss-20b"
    assert seen["body"]["response_format"]["json_schema"]["strict"] is True
    assert seen["body"]["temperature"] == 0
    # Reasoning models consume completion budget on hidden reasoning tokens;
    # 120 caused live 400 json_validate_failed — cap must stay >= 512.
    assert seen["body"]["max_tokens"] >= 512


def test_gemini_classify_success_and_request_shape():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["key"] = request.headers.get("x-goog-api-key")
        seen["body"] = json.loads(request.content)
        return httpx.Response(200, json={"output_text": CLASSIFY_JSON})

    result = asyncio.run(make_gemini(handler).classify_intent("my sick balance?"))
    assert result.intent.value == "LEAVE_BALANCE"
    assert "generativelanguage.googleapis.com/v1beta/interactions" in seen["url"]
    assert seen["key"] == "test-gemini-key"
    assert seen["body"]["response_format"]["mime_type"] == "application/json"


def test_timeout_retries_then_raises():
    calls = {"n": 0}
    sleeps: list[float] = []

    def handler(request):
        calls["n"] += 1
        raise httpx.ConnectTimeout("slow", request=request)

    provider = make_groq(handler, sleeps=sleeps, max_retries=1)
    with pytest.raises(LLMTimeoutError):
        asyncio.run(provider.classify_intent("hi"))
    assert calls["n"] == 2 and len(sleeps) == 1


def test_429_retry_after_honoured_then_success():
    calls = {"n": 0}
    sleeps: list[float] = []

    def handler(request):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(429, headers={"Retry-After": "7"}, json={"error": "slow down"})
        return groq_ok(CLASSIFY_JSON)

    result = asyncio.run(make_groq(handler, sleeps=sleeps, max_retries=2).classify_intent("hi"))
    assert result.intent.value == "LEAVE_BALANCE"
    assert calls["n"] == 2 and sleeps == [7.0]


def test_429_exhaustion_raises_rate_limit():
    def handler(request):
        return httpx.Response(429, json={"error": "slow down"})

    provider = make_gemini(handler, max_retries=2)
    with pytest.raises(LLMRateLimitError):
        asyncio.run(provider.classify_intent("hi"))


def test_5xx_exhaustion_raises_unavailable_with_bounded_attempts():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(503, json={"error": "down"})

    provider = make_groq(handler, max_retries=2)
    with pytest.raises(LLMUnavailableError):
        asyncio.run(provider.classify_intent("hi"))
    assert calls["n"] == 3  # 1 initial + 2 retries, bounded


@pytest.mark.parametrize(
    "content",
    [
        "not json at all",
        "",
        json.dumps({"intent": "LEAVE_BALANCE", "leave_type_code": "SICK", "sql": "DROP TABLE employees"}),
        json.dumps({"intent": "DELETE_EVERYTHING", "leave_type_code": ""}),
        json.dumps({"leave_type_code": "SICK"}),
        json.dumps({"intent": "LEAVE_BALANCE", "leave_type_code": 42}),
    ],
)
def test_malformed_classifier_outputs_rejected(content):
    with pytest.raises(LLMMalformedError):
        parse_classification_text(content)


def test_groq_malformed_body_and_empty_choices():
    bad_json = make_groq(lambda req: httpx.Response(200, content=b"<html>nope</html>"))
    with pytest.raises(LLMMalformedError):
        asyncio.run(bad_json.classify_intent("hi"))

    empty = make_groq(lambda req: httpx.Response(200, json={"choices": []}))
    with pytest.raises(LLMMalformedError):
        asyncio.run(empty.classify_intent("hi"))


def test_groq_content_filter_is_safety_block():
    def handler(request):
        return httpx.Response(200, json={
            "choices": [{"finish_reason": "content_filter", "message": {"content": ""}}]
        })

    with pytest.raises(LLMSafetyBlockError):
        asyncio.run(make_groq(handler).classify_intent("hi"))


def test_gemini_safety_block():
    def handler(request):
        return httpx.Response(200, json={"promptFeedback": {"blockReason": "SAFETY"}})

    with pytest.raises(LLMSafetyBlockError):
        asyncio.run(make_gemini(handler).classify_intent("hi"))


def test_missing_api_key_rejected_at_construction_and_factory(monkeypatch):
    with pytest.raises(LLMConfigError):
        GroqProvider(api_key="", model="openai/gpt-oss-20b")
    with pytest.raises(LLMConfigError):
        GeminiProvider(api_key="", model="gemini-4-hydrogen")

    monkeypatch.setenv("LLM_PROVIDER", "groq")
    monkeypatch.setenv("GROQ_API_KEY", "")
    monkeypatch.setenv("LLM_API_KEY", "")
    with pytest.raises(LLMConfigError):
        build_provider(Settings())


def test_factory_unknown_provider_and_mock_default(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "carrier-pigeon")
    with pytest.raises(LLMConfigError):
        build_provider(Settings())

    monkeypatch.setenv("LLM_PROVIDER", "mock")
    assert build_provider(Settings()).name == "mock"


def test_invalid_key_401_is_config_error_not_retried():
    calls = {"n": 0}

    def handler(request):
        calls["n"] += 1
        return httpx.Response(401, json={"error": "bad key"})

    with pytest.raises(LLMConfigError):
        asyncio.run(make_groq(handler, max_retries=3).classify_intent("hi"))
    assert calls["n"] == 1


def make_generic(handler, sleeps=None, **overrides):
    async def fake_sleep(delay):
        if sleeps is not None:
            sleeps.append(delay)

    params = {
        "base_url": "http://127.0.0.1:11434/v1",
        "api_key": "test-key",
        "model": "llama3.1",
        "name": "local",
        "transport": httpx.MockTransport(handler),
        "sleep": fake_sleep,
        "backoff_base": 0,
    }
    params.update(overrides)
    return GenericProvider(**params)


def test_generic_classify_uses_configured_uri_key_and_model():
    seen = {}

    def handler(request):
        seen["url"] = str(request.url)
        seen["auth"] = request.headers.get("authorization")
        seen["body"] = json.loads(request.content)
        return groq_ok(CLASSIFY_JSON)

    result = asyncio.run(make_generic(handler).classify_intent("my sick balance?"))
    assert result.intent.value == "LEAVE_BALANCE"
    assert seen["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert seen["auth"] == "Bearer test-key"
    assert seen["body"]["model"] == "llama3.1"
    assert seen["body"]["response_format"] == {"type": "json_object"}
    assert seen["body"]["max_tokens"] >= 512


def test_generic_local_without_api_key_sends_no_auth_header():
    seen = {}

    def handler(request):
        seen["auth"] = request.headers.get("authorization")
        return groq_ok(CLASSIFY_JSON)

    provider = make_generic(handler, api_key="", base_url="http://127.0.0.1:1234/v1/")
    result = asyncio.run(provider.classify_intent("hi"))
    assert result.intent.value == "LEAVE_BALANCE"
    assert seen["auth"] is None
    assert provider.endpoint_url == "http://127.0.0.1:1234/v1/chat/completions"


def test_generic_rejects_bad_scheme_and_missing_model():
    with pytest.raises(LLMConfigError):
        GenericProvider(base_url="ftp://example.com/v1", model="m")
    with pytest.raises(LLMConfigError):
        GenericProvider(base_url="http://127.0.0.1:1234/v1", model="")
    with pytest.raises(LLMConfigError):
        GenericProvider(base_url="not-a-url", model="m")


def test_factory_local_and_generic_presets(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "local")
    monkeypatch.setenv("LLM_MODEL", "qwen2.5")
    monkeypatch.setenv("LLM_BASE_URL", "")
    monkeypatch.setenv("LLM_PROVIDER_NAME", "")
    local = build_provider(Settings())
    assert local.name == "local"
    assert local.model == "qwen2.5"
    assert local.endpoint_url == "http://127.0.0.1:1234/v1/chat/completions"

    monkeypatch.setenv("LLM_PROVIDER", "generic")
    monkeypatch.setenv("LLM_BASE_URL", "https://api.example.com/v1/")
    monkeypatch.setenv("LLM_PROVIDER_NAME", "my-gateway")
    monkeypatch.setenv("LLM_API_KEY", "generic-key")
    generic = build_provider(Settings())
    assert generic.name == "my-gateway"
    assert generic.endpoint_url == "https://api.example.com/v1/chat/completions"


def test_factory_generic_requires_base_url_and_model(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "generic")
    monkeypatch.setenv("LLM_BASE_URL", "")
    monkeypatch.setenv("LLM_MODEL", "some-model")
    with pytest.raises(LLMConfigError):
        build_provider(Settings())

    monkeypatch.setenv("LLM_PROVIDER", "local")
    monkeypatch.setenv("LLM_BASE_URL", "http://127.0.0.1:1234/v1")
    monkeypatch.setenv("LLM_MODEL", "")
    with pytest.raises(LLMConfigError):
        build_provider(Settings())


def test_generic_summarize_policy():
    provider = make_generic(lambda req: groq_ok("Local summary text."))
    assert asyncio.run(provider.summarize_policy("q?", ["excerpt"])) == "Local summary text."


def test_policy_summarize_paths():
    groq = make_groq(lambda req: groq_ok("Sick leave is 12 days."))
    assert asyncio.run(groq.summarize_policy("sick?", ["Sick leave: 12 days."])) == "Sick leave is 12 days."

    gemini = make_gemini(lambda req: httpx.Response(200, json={"output_text": "Casual leave is 8 days."}))
    assert asyncio.run(gemini.summarize_policy("casual?", ["Casual leave: 8 days."])) == "Casual leave is 8 days."
