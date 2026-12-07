"""Execution engine. The database is the source of truth; every step is persisted.

`plan` picks the next runnable node in dependency order, `execute` runs it. An orchestrator
(LangGraph, or a plain loop) drives those two calls until the run finishes or pauses.
"""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

from app.core.redaction import redact
from app.domain.workflow import NODE_CONFIGS, Definition, Node, parse_definition, topological_order
from app.engine.nodes import HANDLERS, SIDE_EFFECT_TYPES, NodeContext
from app.errors import NodeError
from app.store.base import In, new_id

log = logging.getLogger("flowpilot.engine")
LEASE_SECONDS = 600
TERMINAL = ("succeeded", "failed", "rejected", "cancelled")
DONE_STEPS = ("succeeded", "skipped", "rejected")


@dataclass
class Session:
    execution_id: str
    worker_id: str
    definition: Definition
    order: list[str]


class Runner:
    def __init__(self, store, clock, llm, http, notifier, secret_resolver):
        self.store, self.clock = store, clock
        self.llm, self.http, self.notifier = llm, http, notifier
        self.secret_resolver = secret_resolver

    # ---- helpers ---------------------------------------------------------
    def log(self, execution_id, level, message, node_id=None, data=None, secrets=()):
        self.store.insert(
            "execution_logs",
            {
                "execution_id": execution_id,
                "node_id": node_id,
                "level": level,
                "message": redact(message, secrets),
                "data": redact(data, secrets),
                "created_at": self.clock.now(),
            },
        )

    def _lease(self) -> datetime:
        return self.clock.now() + timedelta(seconds=LEASE_SECONDS)

    def _steps(self, execution_id) -> dict:
        return {s["node_id"]: s for s in self.store.find("step_executions", {"execution_id": execution_id})}

    def claim(self, execution_id: str, worker_id: str, orchestrator: str) -> Session | None:
        """Atomically take ownership. Duplicate task deliveries get None."""
        execution = self.store.get("executions", execution_id)
        if execution is None or execution["status"] not in ("queued", "waiting"):
            return None
        now = self.clock.now()
        if execution["status"] == "waiting" and execution["resume_at"] and execution["resume_at"] > now:
            return None
        changes = {
            "status": "running",
            "lease_owner": worker_id,
            "lease_expires_at": self._lease(),
            "resume_at": None,
            "orchestrator": orchestrator,
            "started_at": execution["started_at"] or now,
        }
        if not self.store.update("executions", execution_id, changes, expect={"status": execution["status"]}):
            return None
        version = self.store.first(
            "workflow_versions", {"workflow_id": execution["workflow_id"], "version": execution["version"]}
        )
        definition = parse_definition(version["definition"])
        return Session(execution_id, worker_id, definition, topological_order(definition))

    def _leave(self, session: Session, status: str, **fields) -> None:
        changes = {"status": status, "lease_owner": None, "lease_expires_at": None, **fields}
        if status in TERMINAL:
            changes["finished_at"] = self.clock.now()
        if self.store.update(
            "executions", session.execution_id, changes, expect={"status": "running", "lease_owner": session.worker_id}
        ):
            self.log(session.execution_id, "error" if status == "failed" else "info", f"Execution {status}")
        # A cancel request that raced with pausing must still win.
        if status in ("waiting", "awaiting_approval"):
            current = self.store.get("executions", session.execution_id)
            if current["cancel_requested"]:
                self.cancel_paused(session.execution_id)

    def cancel_paused(self, execution_id: str) -> bool:
        now = self.clock.now()
        done = self.store.update(
            "executions",
            execution_id,
            {"status": "cancelled", "finished_at": now, "resume_at": None},
            expect={"status": In(("queued", "waiting", "awaiting_approval"))},
        )
        if done:
            for approval in self.store.find("approvals", {"execution_id": execution_id, "status": "pending"}):
                self.store.update(
                    "approvals",
                    approval["id"],
                    {"status": "cancelled", "decided_at": now},
                    expect={"status": "pending"},
                )
            self.log(execution_id, "info", "Execution cancelled")
        return done

    # ---- planning --------------------------------------------------------
    def plan(self, session: Session) -> str | None:
        execution = self.store.get("executions", session.execution_id)
        if execution["status"] != "running" or execution["lease_owner"] != session.worker_id:
            return None
        if execution["cancel_requested"]:
            self._leave(session, "cancelled")
            return None
        steps = self._steps(session.execution_id)
        for node_id in session.order:
            step = steps.get(node_id)
            if step and step["status"] in DONE_STEPS:
                continue
            edges = session.definition.incoming(node_id)
            active = not edges or any(
                (src := steps.get(e.source)) and src["status"] == "succeeded" and src["branch"] == e.branch
                for e in edges
            )
            if not active:
                node = session.definition.node(node_id)
                record = {
                    "execution_id": session.execution_id,
                    "node_id": node_id,
                    "node_type": node.type,
                    "status": "skipped",
                    "created_at": self.clock.now(),
                }
                steps[node_id] = {**self.store.insert("step_executions", record)}
                continue
            return node_id
        self._leave(session, "succeeded")
        return None

    # ---- execution -------------------------------------------------------
    def _context(self, execution: dict) -> dict:
        outputs = {
            node_id: {"output": s["output"], "status": s["status"]}
            for node_id, s in self._steps(execution["id"]).items()
            if s["status"] == "succeeded"
        }
        return {
            "trigger": execution["trigger_payload"],
            "nodes": outputs,
            "execution": {"id": execution["id"], "trigger_type": execution["trigger_type"]},
        }

    def execute(self, session: Session, node_id: str) -> bool:
        """Run one node. Returns False when the orchestrator should stop."""
        if not self.store.update(
            "executions",
            session.execution_id,
            {"lease_expires_at": self._lease()},
            expect={"status": "running", "lease_owner": session.worker_id},
        ):
            return False
        node = session.definition.node(node_id)
        execution = self.store.get("executions", session.execution_id)
        step = self.store.first("step_executions", {"execution_id": execution["id"], "node_id": node_id})
        if step is None:
            step = self.store.insert(
                "step_executions",
                {
                    "execution_id": execution["id"],
                    "node_id": node_id,
                    "node_type": node.type,
                    "status": "pending",
                    "created_at": self.clock.now(),
                    "started_at": self.clock.now(),
                },
            )
        ctx = NodeContext(
            node=node,
            context=self._context(execution),
            llm=self.llm,
            http=self.http,
            notifier=self.notifier,
            secret_resolver=self.secret_resolver,
        )
        try:
            config = NODE_CONFIGS[node.type].model_validate(node.config)
            if node.type == "approval":
                return self._approval(session, node, config, step, ctx)
            if node.type == "delay":
                return self._delay(session, node, config, step)
            if step["status"] == "running" and node.type in SIDE_EFFECT_TYPES:
                raise NodeError("Interrupted during a side-effecting step; not repeated automatically")
            attempts = step["attempts"] + 1
            self.store.update("step_executions", step["id"], {"status": "running", "attempts": attempts, "error": None})
            step["attempts"] = attempts
            result = HANDLERS[node.type](ctx, config)
        except NodeError as exc:
            return self._failure(session, node, step, ctx, exc)
        except Exception as exc:  # unexpected bug: fail the step, never leak internals or secrets
            log.error("node %s crashed: %s", node.id, type(exc).__name__)
            return self._failure(session, node, step, ctx, NodeError(f"Internal error: {type(exc).__name__}"))
        secrets = tuple(ctx.used_secrets)
        with self.store.transaction():
            for usage in result.llm_usage:
                self.store.insert(
                    "llm_calls",
                    {**usage, "execution_id": execution["id"], "node_id": node.id, "created_at": self.clock.now()},
                )
            if result.notification:
                self.store.insert(
                    "notifications",
                    {
                        **result.notification,
                        "execution_id": execution["id"],
                        "node_id": node.id,
                        "created_at": self.clock.now(),
                    },
                )
            self._succeed(step, result.output, result.branch, redact(ctx.safe_input, secrets))
        self.log(
            execution["id"],
            "info",
            f"Step '{node.id}' succeeded",
            node.id,
            {"type": node.type, "attempt": step["attempts"], "branch": result.branch},
            secrets,
        )
        return True

    def _succeed(self, step, output, branch=None, safe_input=None):
        changes = {
            "status": "succeeded",
            "output": output,
            "branch": branch,
            "error": None,
            "finished_at": self.clock.now(),
        }
        if safe_input is not None:
            changes["input"] = safe_input
        self.store.update("step_executions", step["id"], changes)

    def _failure(self, session, node: Node, step, ctx, exc: NodeError) -> bool:
        secrets = tuple(ctx.used_secrets)
        message = redact(str(exc), secrets)
        safe_input = redact(ctx.safe_input, secrets)
        if exc.retryable and step["attempts"] < node.retry.max_attempts:
            delay = min(node.retry.backoff_seconds * 2 ** (step["attempts"] - 1), 3600)
            self.store.update(
                "step_executions", step["id"], {"status": "retrying", "error": message, "input": safe_input}
            )
            self.log(
                session.execution_id,
                "warning",
                f"Step '{node.id}' attempt {step['attempts']} failed; retrying: {message}",
                node.id,
            )
            if delay <= 0:
                return True
            self._leave(session, "waiting", resume_at=self.clock.now() + timedelta(seconds=delay))
            return False
        self.store.update(
            "step_executions",
            step["id"],
            {"status": "failed", "error": message, "input": safe_input, "finished_at": self.clock.now()},
        )
        self.log(session.execution_id, "error", f"Step '{node.id}' failed: {message}", node.id)
        self._leave(session, "failed", error=f"Step '{node.id}' failed: {message}")
        return False

    def _delay(self, session, node, config, step) -> bool:
        now = self.clock.now()
        if step["status"] == "waiting":
            resume_at = datetime.fromisoformat(step["output"]["resume_at"])
        else:
            resume_at = now + timedelta(seconds=config.seconds)
        if resume_at <= now:
            self._succeed(step, {"resume_at": resume_at.isoformat(), "delayed_seconds": config.seconds})
            self.log(session.execution_id, "info", f"Step '{node.id}' delay elapsed", node.id)
            return True
        self.store.update(
            "step_executions", step["id"], {"status": "waiting", "output": {"resume_at": resume_at.isoformat()}}
        )
        self._leave(session, "waiting", resume_at=resume_at)
        return False

    def _approval(self, session, node, config, step, ctx) -> bool:
        approval = self.store.first("approvals", {"execution_id": session.execution_id, "node_id": node.id})
        if approval is None or approval["status"] == "pending":
            with self.store.transaction():
                if approval is None:
                    details = redact(ctx.render(config.details))
                    now = self.clock.now()
                    expires = config.expires_in_seconds
                    self.store.insert(
                        "approvals",
                        {
                            "id": new_id(),
                            "execution_id": session.execution_id,
                            "node_id": node.id,
                            "status": "pending",
                            "title": str(ctx.render(config.title)),
                            "details": details,
                            "required_role": config.approver_role,
                            "created_at": now,
                            "expires_at": now + timedelta(seconds=expires) if expires else None,
                        },
                    )
                self.store.update("step_executions", step["id"], {"status": "waiting"})
                self._leave(session, "awaiting_approval")
            return False
        decision = approval["status"]
        output = {"decision": decision, "comment": approval["comment"], "decided_by": approval["decided_by"]}
        if decision == "approved":
            self._succeed(step, output, "approved")
            return True
        if any(e.source == node.id and e.branch == "rejected" for e in session.definition.edges):
            self._succeed(step, output, "rejected")
            return True
        self.store.update(
            "step_executions", step["id"], {"status": "rejected", "output": output, "finished_at": self.clock.now()}
        )
        self._leave(session, "rejected", error=f"Approval '{node.id}' was {decision}")
        return False
