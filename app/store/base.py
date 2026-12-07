"""Persistence contract shared by the in-memory (tests/demo) and SQLAlchemy stores.

Records are plain dicts. `update(..., expect=...)` is an atomic compare-and-set, which is what
makes execution claiming, approvals and cancellation safe with several workers.
"""

import uuid
from abc import ABC, abstractmethod
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Any

UNIQUE: dict[str, list[tuple[str, ...]]] = {
    "users": [("email",)],
    "workflows": [("webhook_token",)],
    "workflow_versions": [("workflow_id", "version")],
    "executions": [("workflow_id", "idempotency_key")],
    "step_executions": [("execution_id", "node_id")],
    "approvals": [("execution_id", "node_id")],
    "schedules": [("workflow_id", "position")],
    "secrets": [("name",)],
    "execution_logs": [],
    "audit_events": [],
    "llm_calls": [],
    "notifications": [],
}

DEFAULTS: dict[str, dict] = {
    "users": {"is_active": True},
    "workflows": {"description": "", "is_active": False, "deleted_at": None, "updated_at": None},
    "workflow_versions": {},
    "executions": {
        "idempotency_key": None,
        "payload_hash": None,
        "cancel_requested": False,
        "resume_at": None,
        "lease_owner": None,
        "lease_expires_at": None,
        "error": None,
        "orchestrator": None,
        "created_by": None,
        "started_at": None,
        "finished_at": None,
    },
    "step_executions": {
        "attempts": 0,
        "input": None,
        "output": None,
        "error": None,
        "branch": None,
        "started_at": None,
        "finished_at": None,
    },
    "approvals": {"details": None, "decided_by": None, "comment": None, "expires_at": None, "decided_at": None},
    "schedules": {"cron": None, "interval_seconds": None, "payload": None, "last_run_at": None},
    "secrets": {},
    "execution_logs": {"node_id": None, "data": None},
    "audit_events": {"actor_id": None, "data": None},
    "llm_calls": {"input_tokens": None, "output_tokens": None, "estimated_cost_usd": None},
    "notifications": {"subject": ""},
}


class DuplicateRecord(Exception):
    pass


@dataclass(frozen=True)
class In:
    values: tuple


@dataclass(frozen=True)
class Lte:
    value: Any


def new_id() -> str:
    return str(uuid.uuid4())


class Store(ABC):
    @abstractmethod
    def insert(self, kind: str, record: dict) -> dict: ...

    @abstractmethod
    def get(self, kind: str, record_id: str) -> dict | None: ...

    @abstractmethod
    def find(
        self,
        kind: str,
        where: dict | None = None,
        *,
        order_by: str = "created_at",
        desc: bool = False,
        limit: int | None = None,
        offset: int = 0,
    ) -> list[dict]: ...

    @abstractmethod
    def update(self, kind: str, record_id: str, changes: dict, expect: dict | None = None) -> bool: ...

    @abstractmethod
    def delete(self, kind: str, record_id: str) -> None: ...

    @abstractmethod
    def transaction(self) -> AbstractContextManager: ...

    def first(self, kind: str, where: dict) -> dict | None:
        rows = self.find(kind, where, limit=1)
        return rows[0] if rows else None
