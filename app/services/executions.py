"""Starting, inspecting and cancelling executions."""

from __future__ import annotations

import hashlib
import json

from app.core.redaction import redact
from app.errors import Conflict, NotFound, PayloadTooLarge, ValidationFailed
from app.services.auth import require
from app.store.base import DuplicateRecord

ACTIVE = ("queued", "running", "waiting", "awaiting_approval")


class ExecutionService:
    def __init__(self, store, clock, settings, runner, dispatcher, audit):
        self.store, self.clock, self.settings = store, clock, settings
        self.runner, self.dispatcher, self.audit = runner, dispatcher, audit

    def start(
        self, workflow: dict, trigger_type: str, payload: dict, *, actor=None, idempotency_key: str | None = None
    ) -> tuple[dict, bool]:
        """Create and dispatch an execution. Returns (execution, created)."""
        if not isinstance(payload, dict):
            raise ValidationFailed("Payload must be a JSON object")
        try:
            canonical = json.dumps(payload, sort_keys=True, allow_nan=False)
        except (TypeError, ValueError) as exc:
            raise ValidationFailed("Payload must be valid JSON") from exc
        if len(canonical.encode()) > self.settings.max_body_bytes:
            raise PayloadTooLarge("Payload is too large")
        digest = hashlib.sha256(canonical.encode()).hexdigest()
        if idempotency_key is not None and not 1 <= len(idempotency_key) <= 200:
            raise ValidationFailed("Idempotency key must be 1-200 characters")
        try:
            with self.store.transaction():
                execution = self.store.insert(
                    "executions",
                    {
                        "workflow_id": workflow["id"],
                        "version": workflow["current_version"],
                        "status": "queued",
                        "trigger_type": trigger_type,
                        "trigger_payload": payload,
                        "idempotency_key": idempotency_key,
                        "payload_hash": digest,
                        "created_by": actor["id"] if actor else None,
                        "created_at": self.clock.now(),
                    },
                )
                self.audit(actor, "execution.started", "execution", execution["id"], {"trigger": trigger_type})
        except DuplicateRecord:
            existing = self.store.first(
                "executions", {"workflow_id": workflow["id"], "idempotency_key": idempotency_key}
            )
            if existing is None:
                raise
            if existing["payload_hash"] != digest:
                raise Conflict("Idempotency key was already used with a different payload") from None
            return existing, False
        self.dispatcher.dispatch(execution["id"])
        return self.store.get("executions", execution["id"]), True

    def run_manual(self, actor, workflow_id: str, payload: dict, idempotency_key: str | None = None):
        require(actor, "execution:run")
        workflow = self.store.get("workflows", workflow_id)
        if workflow is None or workflow["deleted_at"]:
            raise NotFound("Workflow not found")
        key = f"manual:{idempotency_key}" if idempotency_key else None
        execution, created = self.start(workflow, "manual", payload, actor=actor, idempotency_key=key)
        return self.public(execution), created

    def _row(self, execution_id: str) -> dict:
        row = self.store.get("executions", execution_id)
        if row is None:
            raise NotFound("Execution not found")
        return row

    @staticmethod
    def public(row: dict) -> dict:
        keys = (
            "id",
            "workflow_id",
            "version",
            "status",
            "trigger_type",
            "trigger_payload",
            "cancel_requested",
            "resume_at",
            "error",
            "orchestrator",
            "created_by",
            "created_at",
            "started_at",
            "finished_at",
        )
        return redact({k: row[k] for k in keys})

    def get(self, actor, execution_id: str) -> dict:
        require(actor, "execution:read")
        data = self.public(self._row(execution_id))
        data["steps"] = redact(self.store.find("step_executions", {"execution_id": execution_id}))
        return data

    def list(self, actor, workflow_id=None, status=None, limit=50, offset=0) -> list[dict]:
        require(actor, "execution:read")
        where = {k: v for k, v in (("workflow_id", workflow_id), ("status", status)) if v}
        rows = self.store.find("executions", where, desc=True, limit=limit, offset=offset)
        return [self.public(r) for r in rows]

    def logs(self, actor, execution_id: str) -> list[dict]:
        require(actor, "execution:read")
        self._row(execution_id)
        return self.store.find("execution_logs", {"execution_id": execution_id})

    def cancel(self, actor, execution_id: str) -> dict:
        require(actor, "execution:run")
        row = self._row(execution_id)
        if row["status"] not in ACTIVE:
            raise Conflict(f"Execution is already {row['status']}")
        with self.store.transaction():
            self.store.update("executions", execution_id, {"cancel_requested": True})
            # Paused runs stop now; a running one stops before its next step.
            self.runner.cancel_paused(execution_id)
            self.audit(actor, "execution.cancel_requested", "execution", execution_id, None)
        return self.public(self._row(execution_id))
