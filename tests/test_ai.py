import json

import pytest

from app.ai.anthropic import AnthropicProvider
from app.ai.base import LLMError, LLMRequest
from app.ai.factory import build_provider
from app.ai.mock import MockProvider
from tests.conftest import make_app, make_settings, node, run

REQUEST = LLMRequest(task="generate", system="s", prompt="p", params={"prompt": "p"})


def test_mock_is_labelled_and_deterministic():
    first, second = MockProvider().complete(REQUEST), MockProvider().complete(REQUEST)
    assert first.text == second.text and first.text.startswith("[MOCK")
    assert first.is_mock and first.provider == "mock"
    assert first.input_tokens is None and first.estimated_cost_usd is None


def test_mock_extraction():
    request = LLMRequest(
        task="extract",
        system="",
        prompt="",
        params={
            "text": "Invoice No: A-1\nTotal: $1,200.50",
            "fields": [
                {"name": "invoice_number", "type": "string", "aliases": ["Invoice No"]},
                {"name": "total", "type": "number"},
                {"name": "vendor", "type": "string"},
            ],
        },
    )
    assert json.loads(MockProvider().complete(request).text) == {
        "invoice_number": "A-1",
        "total": 1200.5,
        "vendor": None,
    }


def test_llm_usage_is_recorded(env):
    app, users, _ = env
    run(app, users["editor"], {"nodes": [node("s", "ai_summarize", {"text": "one two three"})]})
    call = app.store.find("llm_calls")[0]
    assert call["is_mock"] and call["model"] == "mock-deterministic-v1"


def adapter(server, **kwargs):
    return AnthropicProvider("test-key-not-real", "test-model", server.url, server.client, **kwargs)


def test_anthropic_adapter_request_and_usage(server):
    server.responses = [
        (
            200,
            {
                "model": "test-model",
                "content": [{"type": "text", "text": "hello"}],
                "usage": {"input_tokens": 1000, "output_tokens": 500},
            },
            {},
        )
    ]
    response = adapter(server, input_cost_per_mtok=2.0, output_cost_per_mtok=10.0).complete(REQUEST)
    assert (response.text, response.is_mock, response.provider) == ("hello", False, "anthropic")
    assert response.estimated_cost_usd == pytest.approx(0.007)
    sent = server.requests[0]
    assert sent["path"] == "/v1/messages"
    assert {k.lower(): v for k, v in sent["headers"].items()}["x-api-key"] == "test-key-not-real"
    assert json.loads(sent["body"])["messages"] == [{"role": "user", "content": "p"}]


def test_cost_is_unknown_without_prices(server):
    server.responses = [(200, {"content": [{"type": "text", "text": "x"}], "usage": {}}, {})]
    assert adapter(server).complete(REQUEST).estimated_cost_usd is None


@pytest.mark.parametrize(
    "status, body, retryable",
    [(429, {}, True), (500, {}, True), (401, {"error": "test-key-not-real"}, False), (200, b"junk", True)],
)
def test_anthropic_errors(server, status, body, retryable):
    server.responses = [(status, body, {})]
    with pytest.raises(LLMError) as info:
        adapter(server).complete(REQUEST)
    assert info.value.retryable is retryable and "test-key" not in str(info.value)


def test_real_provider_never_falls_back_to_mock():
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY"):
        build_provider(make_settings(llm_provider="anthropic"))
    assert build_provider(make_settings()).is_mock
    assert make_app()[0].llm.is_mock
