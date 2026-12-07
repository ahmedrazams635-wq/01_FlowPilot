"""Periodic maintenance: schedules, delayed resumes, lost messages, crashed workers, expiry."""

import logging
from datetime import timedelta

from app.errors import AppError
from app.services.workflows import next_fire
from app.store.base import In, Lte

log = logging.getLogger("flowpilot.scheduler")
REQUEUE_AFTER_SECONDS = 60
BATCH = 200


class Scheduler:
    def __init__(self, store, clock, executions, approvals, dispatcher):
        self.store, self.clock = store, clock
        self.executions, self.approvals, self.dispatcher = executions, approvals, dispatcher

    def tick(self) -> dict:
        return {
            "expired": self._expire_approvals(),
            "recovered": self._recover(),
            "scheduled": self._fire_schedules(),
            "resumed": self._resume(),
        }

    def _fire_schedules(self) -> int:
        now, count = self.clock.now(), 0
        for schedule in self.store.find("schedules", {"next_run_at": Lte(now)}, order_by="next_run_at", limit=BATCH):
            workflow = self.store.get("workflows", schedule["workflow_id"])
            if not workflow or not workflow["is_active"] or workflow["deleted_at"]:
                continue
            slot = schedule["next_run_at"]
            # Idempotency key per slot: a crash or a second scheduler cannot double-fire.
            _, created = self.executions.start(
                workflow,
                "schedule",
                schedule["payload"] or {},
                idempotency_key=f"schedule:{schedule['id']}:{slot.isoformat()}",
            )
            # Missed slots are collapsed into one run rather than replayed.
            self.store.update(
                "schedules",
                schedule["id"],
                {"last_run_at": now, "next_run_at": next_fire(schedule["cron"], schedule["interval_seconds"], now)},
                expect={"next_run_at": slot},
            )
            count += created
        return count

    def _resume(self) -> int:
        due = self.store.find(
            "executions", {"status": "waiting", "resume_at": Lte(self.clock.now())}, order_by="resume_at", limit=BATCH
        )
        for execution in due:
            self.dispatcher.dispatch(execution["id"])
        return len(due)

    def _recover(self) -> int:
        now = self.clock.now()
        count = 0
        for execution in self.store.find(
            "executions", {"status": "running", "lease_expires_at": Lte(now)}, limit=BATCH
        ):
            if self.store.update(
                "executions",
                execution["id"],
                {"status": "queued", "lease_owner": None, "lease_expires_at": None},
                expect={"status": "running", "lease_owner": execution["lease_owner"]},
            ):
                self.dispatcher.dispatch(execution["id"])
                count += 1
        stale = Lte(now - timedelta(seconds=REQUEUE_AFTER_SECONDS))
        for execution in self.store.find("executions", {"status": In(("queued",)), "created_at": stale}, limit=BATCH):
            self.dispatcher.dispatch(execution["id"])  # duplicates are harmless: claiming is atomic
            count += 1
        return count

    def _expire_approvals(self) -> int:
        count = 0
        for approval in self.store.find(
            "approvals", {"status": "pending", "expires_at": Lte(self.clock.now())}, limit=BATCH
        ):
            try:
                self.approvals.expire(approval)
                count += 1
            except AppError as exc:
                log.info("approval %s not expired: %s", approval["id"], exc.message)
        return count
