"""Human approval decisions."""

from __future__ import annotations

from app.errors import Conflict, Forbidden, NotFound, ValidationFailed
from app.services.auth import require


class ApprovalService:
    def __init__(self, store, clock, dispatcher, audit):
        self.store, self.clock, self.dispatcher, self.audit = store, clock, dispatcher, audit

    def list(self, actor, status: str | None = "pending", limit=50, offset=0) -> list[dict]:
        require(actor, "execution:read")
        return self.store.find("approvals", {"status": status} if status else {}, desc=True, limit=limit, offset=offset)

    def get(self, actor, approval_id: str) -> dict:
        require(actor, "execution:read")
        approval = self.store.get("approvals", approval_id)
        if approval is None:
            raise NotFound("Approval not found")
        return approval

    def decide(self, actor, approval_id: str, decision: str, comment: str = "") -> dict:
        require(actor, "approval:decide")
        approval = self.get(actor, approval_id)
        if decision not in ("approved", "rejected"):
            raise ValidationFailed("Decision must be 'approved' or 'rejected'")
        if actor["role"] not in ("admin", approval["required_role"]):
            raise Forbidden(f"This approval requires the '{approval['required_role']}' role")
        if approval["expires_at"] and approval["expires_at"] <= self.clock.now():
            raise Conflict("Approval has expired")
        self._apply(approval, decision, actor, comment[:2000])
        return self.store.get("approvals", approval_id)

    def expire(self, approval: dict) -> None:
        self._apply(approval, "expired", None, "Approval window elapsed")

    def _apply(self, approval, status, actor, comment):
        with self.store.transaction():
            changed = self.store.update(
                "approvals",
                approval["id"],
                {
                    "status": status,
                    "comment": comment,
                    "decided_by": actor["id"] if actor else None,
                    "decided_at": self.clock.now(),
                },
                expect={"status": "pending"},
            )
            if not changed:
                raise Conflict("Approval has already been decided")
            if not self.store.update(
                "executions",
                approval["execution_id"],
                {"status": "queued"},
                expect={"status": "awaiting_approval", "cancel_requested": False},
            ):
                raise Conflict("Execution is no longer awaiting approval")
            self.audit(
                actor,
                f"approval.{status}",
                "approval",
                approval["id"],
                {"execution_id": approval["execution_id"], "node_id": approval["node_id"], "comment": comment},
            )
        self.dispatcher.dispatch(approval["execution_id"])
