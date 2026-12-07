"""Provider-neutral LLM interface."""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field


@dataclass
class LLMRequest:
    task: str  # classify | extract | generate | summarize
    system: str
    prompt: str
    max_tokens: int = 600
    timeout: float = 30.0
    params: dict = field(default_factory=dict)  # structured task inputs


@dataclass
class LLMResponse:
    text: str
    provider: str
    model: str
    is_mock: bool
    latency_ms: int
    input_tokens: int | None = None
    output_tokens: int | None = None
    estimated_cost_usd: float | None = None

    def usage(self) -> dict:
        return {
            k: getattr(self, k)
            for k in (
                "provider",
                "model",
                "is_mock",
                "latency_ms",
                "input_tokens",
                "output_tokens",
                "estimated_cost_usd",
            )
        }


class LLMError(Exception):
    def __init__(self, message: str, retryable: bool = False):
        super().__init__(message)
        self.retryable = retryable


class LLMProvider(ABC):
    name: str
    model: str
    is_mock: bool = False

    @abstractmethod
    def complete(self, request: LLMRequest) -> LLMResponse: ...
