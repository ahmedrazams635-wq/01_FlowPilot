"""Wires settings, adapters, engine and services together."""

from dataclasses import dataclass

from app.ai.factory import build_provider
from app.config import Settings
from app.core.clock import Clock
from app.core.redaction import redact
from app.core.safe_http import SafeHttpClient
from app.core.security import SecretBox
from app.engine.orchestrator import LangGraphOrchestrator, LocalOrchestrator
from app.engine.runner import Runner
from app.notifications import OutboxAdapter, WebhookAdapter
from app.services.approvals import ApprovalService
from app.services.auth import AuthService
from app.services.executions import ExecutionService
from app.services.scheduler import Scheduler
from app.services.secrets import SecretService
from app.services.triggers import TriggerService
from app.services.workflows import WorkflowService
from app.worker.dispatch import RecordingDispatcher


@dataclass
class Container:
    settings: Settings
    store: object
    clock: object
    llm: object
    runner: Runner
    orchestrator: LocalOrchestrator
    dispatcher: object
    auth: AuthService
    secrets: SecretService
    workflows: WorkflowService
    executions: ExecutionService
    approvals: ApprovalService
    triggers: TriggerService
    scheduler: Scheduler


def build_container(
    settings: Settings, store=None, *, clock=None, llm=None, http=None, notifier=None, dispatcher=None
) -> Container:
    clock = clock or Clock()
    if store is None:
        from app.store.sql import SqlStore

        store = SqlStore(settings.database_url)
    box = SecretBox(settings.encryption_key)
    llm = llm or build_provider(settings)
    http = http or SafeHttpClient(settings.http_allowed_private_hosts)
    if notifier is None:
        notifier = (
            WebhookAdapter(settings.notification_webhook_url or "", http)
            if settings.notification_adapter == "webhook"
            else OutboxAdapter()
        )

    def audit(actor, action, entity_type, entity_id, data):
        store.insert(
            "audit_events",
            {
                "actor_id": actor["id"] if actor else None,
                "action": action,
                "entity_type": entity_type,
                "entity_id": entity_id,
                "data": redact(data),
                "created_at": clock.now(),
            },
        )

    secrets = SecretService(store, clock, box, audit)
    runner = Runner(store, clock, llm, http, notifier, secrets.resolve)
    orchestrator = LangGraphOrchestrator(runner) if settings.orchestrator == "langgraph" else LocalOrchestrator(runner)
    if dispatcher is None:
        if settings.execution_mode == "celery":
            from app.worker.celery_app import celery
            from app.worker.dispatch import CeleryDispatcher

            dispatcher = CeleryDispatcher(celery)
        else:
            dispatcher = RecordingDispatcher()
            dispatcher.auto_run = True
    if isinstance(dispatcher, RecordingDispatcher):
        dispatcher.orchestrator = orchestrator
    workflows = WorkflowService(store, clock, box, audit, runner.cancel_paused)
    executions = ExecutionService(store, clock, settings, runner, dispatcher, audit)
    approvals = ApprovalService(store, clock, dispatcher, audit)
    return Container(
        settings=settings,
        store=store,
        clock=clock,
        llm=llm,
        runner=runner,
        orchestrator=orchestrator,
        dispatcher=dispatcher,
        auth=AuthService(store, clock, settings, audit),
        secrets=secrets,
        workflows=workflows,
        executions=executions,
        approvals=approvals,
        triggers=TriggerService(store, clock, settings, box, workflows, executions),
        scheduler=Scheduler(store, clock, executions, approvals, dispatcher),
    )
