"""Configurable notification adapters."""

import json
from abc import ABC, abstractmethod

from app.core.safe_http import SafeHttpClient, TransportError, UnsafeRequest
from app.errors import NodeError


class NotificationAdapter(ABC):
    name: str

    @abstractmethod
    def send(self, message: dict, timeout: float) -> bool:
        """Return True only if the message really left the system."""


class OutboxAdapter(NotificationAdapter):
    """Records notifications in the database without delivering them (safe demo default)."""

    name = "outbox"

    def send(self, message: dict, timeout: float) -> bool:
        return False


class WebhookAdapter(NotificationAdapter):
    name = "webhook"

    def __init__(self, url: str, http: SafeHttpClient):
        if not url:
            raise RuntimeError("NOTIFICATION_WEBHOOK_URL is required when NOTIFICATION_ADAPTER=webhook")
        self.url, self.http = url, http

    def send(self, message: dict, timeout: float) -> bool:
        try:
            response = self.http.request(
                "POST", self.url, {"content-type": "application/json"}, json.dumps(message).encode(), timeout
            )
        except TransportError as exc:
            raise NodeError(f"Notification delivery failed: {exc}", retryable=True) from exc
        except UnsafeRequest as exc:
            raise NodeError(f"Notification blocked: {exc}") from exc
        if response.status >= 300:
            raise NodeError(
                f"Notification endpoint returned HTTP {response.status}",
                retryable=response.status >= 500 or response.status == 429,
            )
        return True
