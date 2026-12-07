"""Anthropic Messages API adapter (standard library transport)."""

import json
import time

from app.ai.base import LLMError, LLMProvider, LLMRequest, LLMResponse
from app.core.safe_http import SafeHttpClient, TransportError, UnsafeRequest


class AnthropicProvider(LLMProvider):
    name = "anthropic"
    is_mock = False

    def __init__(
        self,
        api_key: str,
        model: str,
        base_url: str = "https://api.anthropic.com",
        http: SafeHttpClient | None = None,
        input_cost_per_mtok: float | None = None,
        output_cost_per_mtok: float | None = None,
    ):
        if not api_key:
            raise RuntimeError("ANTHROPIC_API_KEY is required when LLM_PROVIDER=anthropic")
        self._api_key = api_key
        self.model = model
        self.url = base_url.rstrip("/") + "/v1/messages"
        self.http = http or SafeHttpClient()
        self.input_cost = input_cost_per_mtok
        self.output_cost = output_cost_per_mtok

    def complete(self, request: LLMRequest) -> LLMResponse:
        payload = {
            "model": self.model,
            "max_tokens": request.max_tokens,
            "messages": [{"role": "user", "content": request.prompt}],
        }
        if request.system:
            payload["system"] = request.system
        headers = {"x-api-key": self._api_key, "anthropic-version": "2023-06-01", "content-type": "application/json"}
        started = time.monotonic()
        try:
            response = self.http.request("POST", self.url, headers, json.dumps(payload).encode(), request.timeout)
        except TransportError as exc:
            raise LLMError(str(exc), retryable=True) from exc
        except UnsafeRequest as exc:
            raise LLMError(str(exc)) from exc
        latency = int((time.monotonic() - started) * 1000)
        if response.status != 200:
            # The provider's response body is deliberately not echoed into errors or logs.
            raise LLMError(
                f"Anthropic API returned HTTP {response.status}",
                retryable=response.status in (408, 409, 429) or response.status >= 500,
            )
        try:
            data = json.loads(response.body)
            text = "".join(b.get("text", "") for b in data["content"] if b.get("type") == "text")
        except (ValueError, KeyError, TypeError, AttributeError) as exc:
            raise LLMError("Anthropic API returned an unexpected response", retryable=True) from exc
        if not text:
            raise LLMError("Anthropic API returned no text", retryable=True)
        usage = data.get("usage") or {}
        tokens_in, tokens_out = usage.get("input_tokens"), usage.get("output_tokens")
        cost = None
        if None not in (tokens_in, tokens_out, self.input_cost, self.output_cost):
            cost = round((tokens_in * self.input_cost + tokens_out * self.output_cost) / 1_000_000, 8)
        return LLMResponse(
            text=text,
            provider=self.name,
            model=data.get("model", self.model),
            is_mock=False,
            latency_ms=latency,
            input_tokens=tokens_in,
            output_tokens=tokens_out,
            estimated_cost_usd=cost,
        )
