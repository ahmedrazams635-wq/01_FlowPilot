"""Environment-based configuration. No secrets have usable built-in defaults."""

import os

from pydantic import BaseModel, Field


class Settings(BaseModel):
    environment: str = "development"
    secret_key: str = Field(repr=False)
    encryption_key: str = Field(repr=False)
    database_url: str = Field("postgresql+psycopg://flowpilot@localhost:5432/flowpilot", repr=False)
    redis_url: str = Field("redis://localhost:6379/0", repr=False)
    execution_mode: str = "celery"  # celery | inline
    orchestrator: str = "langgraph"  # langgraph | local
    token_ttl_seconds: int = 3600
    llm_provider: str = "mock"  # mock | anthropic
    llm_model: str = "claude-haiku-5-5"
    anthropic_api_key: str | None = Field(None, repr=False)
    anthropic_base_url: str = "https://api.anthropic.com"
    llm_input_cost_per_mtok: float | None = None
    llm_output_cost_per_mtok: float | None = None
    http_allowed_private_hosts: list[str] = []
    notification_adapter: str = "outbox"  # outbox | webhook
    notification_webhook_url: str | None = Field(None, repr=False)
    cors_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]
    webhook_tolerance_seconds: int = 300
    max_body_bytes: int = 262_144

    @classmethod
    def from_env(cls, env: dict | None = None) -> "Settings":
        env = dict(os.environ if env is None else env)
        values: dict = {}
        for name in cls.model_fields:
            raw = env.get(name.upper())
            if raw is None or raw == "":
                continue
            if name in ("http_allowed_private_hosts", "cors_origins"):
                values[name] = [p.strip() for p in raw.split(",") if p.strip()]
            else:
                values[name] = raw
        missing = [n.upper() for n in ("secret_key", "encryption_key") if n not in values]
        if missing:
            raise RuntimeError(f"Missing required environment variables: {', '.join(missing)}")
        settings = cls(**values)
        if len(settings.secret_key) < 32:
            raise RuntimeError("SECRET_KEY must be at least 32 characters")
        for name, allowed in (
            ("execution_mode", {"celery", "inline"}),
            ("orchestrator", {"langgraph", "local"}),
            ("llm_provider", {"mock", "anthropic"}),
            ("notification_adapter", {"outbox", "webhook"}),
        ):
            if getattr(settings, name) not in allowed:
                raise RuntimeError(f"{name.upper()} must be one of {sorted(allowed)}")
        return settings
