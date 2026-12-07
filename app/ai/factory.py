from app.ai.anthropic import AnthropicProvider
from app.ai.base import LLMProvider
from app.ai.mock import MockProvider
from app.config import Settings


def build_provider(settings: Settings) -> LLMProvider:
    if settings.llm_provider == "anthropic":
        # Fails loudly without a key: never silently falls back to the mock.
        return AnthropicProvider(
            settings.anthropic_api_key or "",
            settings.llm_model,
            settings.anthropic_base_url,
            input_cost_per_mtok=settings.llm_input_cost_per_mtok,
            output_cost_per_mtok=settings.llm_output_cost_per_mtok,
        )
    return MockProvider()
