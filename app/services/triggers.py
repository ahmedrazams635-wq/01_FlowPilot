"""Webhook and event triggers."""

import hashlib
import hmac
import json

from app.core.security import sign_webhook
from app.errors import AuthError, NotFound, PayloadTooLarge, ValidationFailed
from app.services.auth import require


class TriggerService:
    def __init__(self, store, clock, settings, box, workflows, executions):
        self.store, self.clock, self.settings, self.box = store, clock, settings, box
        self.workflows, self.executions = workflows, executions

    def _has_trigger(self, workflow, kind, event_type=None) -> bool:
        triggers = self.workflows.definition(workflow["id"], workflow["current_version"])["triggers"]
        return any(t["type"] == kind and (event_type is None or t["event_type"] == event_type) for t in triggers)

    def webhook(
        self, token: str, body: bytes, timestamp: str | None, signature: str | None, idempotency_key: str | None = None
    ) -> tuple[dict, bool]:
        if len(body) > self.settings.max_body_bytes:
            raise PayloadTooLarge("Payload is too large")
        workflow = self.store.first("workflows", {"webhook_token": token, "deleted_at": None})
        if workflow is None or not workflow["is_active"] or not self._has_trigger(workflow, "webhook"):
            raise NotFound("Unknown webhook")
        if not timestamp or not signature:
            raise AuthError("Missing webhook signature headers")
        try:
            age = abs(self.clock.now().timestamp() - int(timestamp))
        except ValueError as exc:
            raise AuthError("Invalid webhook timestamp") from exc
        if age > self.settings.webhook_tolerance_seconds:
            raise AuthError("Webhook timestamp is outside the accepted window")
        secret = self.box.decrypt(workflow["webhook_secret_encrypted"])
        expected = sign_webhook(secret, timestamp, idempotency_key or "", body)
        if not hmac.compare_digest(expected.encode(), signature.encode()):
            raise AuthError("Invalid webhook signature")
        try:
            payload = json.loads(body.decode() or "{}")
        except (ValueError, UnicodeDecodeError, RecursionError) as exc:
            raise ValidationFailed("Body must be valid JSON") from exc
        key = f"key:{idempotency_key}" if idempotency_key else f"body:{hashlib.sha256(body).hexdigest()}"
        execution, created = self.executions.start(workflow, "webhook", payload, idempotency_key=key)
        return {"execution_id": execution["id"], "status": execution["status"]}, created

    def emit_event(self, actor, event_type: str, payload: dict, event_id: str | None = None) -> list[dict]:
        require(actor, "execution:run")
        if not event_type or len(event_type) > 100:
            raise ValidationFailed("event type must be 1-100 characters")
        started = []
        for workflow in self.store.find("workflows", {"is_active": True, "deleted_at": None}):
            if self._has_trigger(workflow, "event", event_type):
                key = f"event:{event_type}:{event_id}" if event_id else None
                execution, created = self.executions.start(workflow, "event", payload, actor=actor, idempotency_key=key)
                started.append({"workflow_id": workflow["id"], "execution_id": execution["id"], "created": created})
        return started
