"""Workflow management: CRUD, versions, activation and schedules."""

from __future__ import annotations

import secrets
from datetime import timedelta

from app.core import cron
from app.domain.workflow import parse_definition
from app.errors import Conflict, NotFound, ValidationFailed
from app.services.auth import require
from app.services.executions import ACTIVE
from app.store.base import In


class WorkflowService:
    def __init__(self, store, clock, box, audit, cancel_paused):
        self.store, self.clock, self.box, self.audit = store, clock, box, audit
        self.cancel_paused = cancel_paused

    def _row(self, workflow_id: str) -> dict:
        row = self.store.get("workflows", workflow_id)
        if row is None or row["deleted_at"]:
            raise NotFound("Workflow not found")
        return row

    def definition(self, workflow_id: str, version: int) -> dict:
        record = self.store.first("workflow_versions", {"workflow_id": workflow_id, "version": version})
        if record is None:
            raise NotFound("Workflow version not found")
        return record["definition"]

    def public(self, row: dict) -> dict:
        data = {
            k: row[k]
            for k in (
                "id",
                "name",
                "description",
                "is_active",
                "current_version",
                "owner_id",
                "created_at",
                "updated_at",
            )
        }
        data["webhook_path"] = f"/api/v1/webhooks/{row['webhook_token']}"
        data["definition"] = self.definition(row["id"], row["current_version"])
        return data

    @staticmethod
    def _clean(name: str) -> str:
        name = (name or "").strip()
        if not 1 <= len(name) <= 200:
            raise ValidationFailed("Name must be 1-200 characters")
        return name

    def create(self, actor, name: str, definition: dict, description: str = "") -> tuple[dict, str]:
        """Returns the workflow and its webhook signing secret (shown only once)."""
        require(actor, "workflow:write")
        normalized = parse_definition(definition).model_dump(mode="json")
        signing = secrets.token_urlsafe(32)
        now = self.clock.now()
        with self.store.transaction():
            row = self.store.insert(
                "workflows",
                {
                    "name": self._clean(name),
                    "description": description,
                    "current_version": 1,
                    "owner_id": actor["id"],
                    "webhook_token": secrets.token_urlsafe(24),
                    "webhook_secret_encrypted": self.box.encrypt(signing),
                    "created_at": now,
                    "updated_at": now,
                },
            )
            self.store.insert(
                "workflow_versions",
                {
                    "workflow_id": row["id"],
                    "version": 1,
                    "definition": normalized,
                    "created_by": actor["id"],
                    "created_at": now,
                },
            )
            self.audit(actor, "workflow.created", "workflow", row["id"], None)
        return self.public(row), signing

    def get(self, actor, workflow_id: str) -> dict:
        require(actor, "workflow:read")
        return self.public(self._row(workflow_id))

    def list(self, actor, limit=50, offset=0) -> list[dict]:
        require(actor, "workflow:read")
        rows = self.store.find("workflows", {"deleted_at": None}, desc=True, limit=limit, offset=offset)
        return [self.public(r) for r in rows]

    def update(self, actor, workflow_id: str, name=None, description=None, definition=None) -> dict:
        require(actor, "workflow:write")
        row = self._row(workflow_id)
        changes: dict = {"updated_at": self.clock.now()}
        if name is not None:
            changes["name"] = self._clean(name)
        if description is not None:
            changes["description"] = description
        with self.store.transaction():
            if definition is not None:
                normalized = parse_definition(definition).model_dump(mode="json")
                if normalized != self.definition(workflow_id, row["current_version"]):
                    version = row["current_version"] + 1
                    changes["current_version"] = version
            if not self.store.update(
                "workflows",
                workflow_id,
                changes,
                expect={"current_version": row["current_version"], "deleted_at": None},
            ):
                raise Conflict("Workflow was modified concurrently; reload and retry")
            if "current_version" in changes:
                self.store.insert(
                    "workflow_versions",
                    {
                        "workflow_id": workflow_id,
                        "version": changes["current_version"],
                        "definition": normalized,
                        "created_by": actor["id"],
                        "created_at": self.clock.now(),
                    },
                )
                if row["is_active"]:
                    self._sync_schedules(workflow_id, changes["current_version"])
            self.audit(
                actor,
                "workflow.updated",
                "workflow",
                workflow_id,
                {"version": changes.get("current_version", row["current_version"])},
            )
        return self.public(self._row(workflow_id))

    def versions(self, actor, workflow_id: str) -> list[dict]:
        require(actor, "workflow:read")
        self._row(workflow_id)
        return self.store.find("workflow_versions", {"workflow_id": workflow_id}, order_by="version", desc=True)

    def duplicate(self, actor, workflow_id: str, name: str | None = None) -> tuple[dict, str]:
        require(actor, "workflow:write")
        row = self._row(workflow_id)
        return self.create(
            actor,
            name or f"{row['name'][:190]} (copy)",
            self.definition(workflow_id, row["current_version"]),
            row["description"],
        )

    def set_active(self, actor, workflow_id: str, active: bool) -> dict:
        require(actor, "workflow:write")
        row = self._row(workflow_id)
        with self.store.transaction():
            if active:
                parse_definition(self.definition(workflow_id, row["current_version"]))
            self.store.update("workflows", workflow_id, {"is_active": active, "updated_at": self.clock.now()})
            if active:
                self._sync_schedules(workflow_id, row["current_version"])
            else:
                self._clear_schedules(workflow_id)
            self.audit(actor, "workflow.activated" if active else "workflow.deactivated", "workflow", workflow_id, None)
        return self.public(self._row(workflow_id))

    def rotate_webhook_secret(self, actor, workflow_id: str) -> str:
        require(actor, "workflow:write")
        self._row(workflow_id)
        signing = secrets.token_urlsafe(32)
        self.store.update("workflows", workflow_id, {"webhook_secret_encrypted": self.box.encrypt(signing)})
        self.audit(actor, "workflow.webhook_secret_rotated", "workflow", workflow_id, None)
        return signing

    def delete(self, actor, workflow_id: str) -> None:
        """Soft delete: execution history is retained."""
        require(actor, "workflow:write")
        self._row(workflow_id)
        with self.store.transaction():
            self.store.update("workflows", workflow_id, {"deleted_at": self.clock.now(), "is_active": False})
            self._clear_schedules(workflow_id)
            for run in self.store.find("executions", {"workflow_id": workflow_id, "status": In(ACTIVE)}):
                self.store.update("executions", run["id"], {"cancel_requested": True})
                self.cancel_paused(run["id"])
            self.audit(actor, "workflow.deleted", "workflow", workflow_id, None)

    def _clear_schedules(self, workflow_id: str):
        for schedule in self.store.find("schedules", {"workflow_id": workflow_id}):
            self.store.delete("schedules", schedule["id"])

    def _sync_schedules(self, workflow_id: str, version: int):
        self._clear_schedules(workflow_id)
        now = self.clock.now()
        triggers = self.definition(workflow_id, version)["triggers"]
        for position, trigger in enumerate(t for t in triggers if t["type"] == "schedule"):
            self.store.insert(
                "schedules",
                {
                    "workflow_id": workflow_id,
                    "position": position,
                    "cron": trigger["cron"],
                    "interval_seconds": trigger["interval_seconds"],
                    "payload": trigger["payload"],
                    "next_run_at": next_fire(trigger["cron"], trigger["interval_seconds"], now),
                    "created_at": now,
                },
            )


def next_fire(expression, interval_seconds, after):
    if expression:
        return cron.next_run(expression, after)
    return after + timedelta(seconds=interval_seconds)
