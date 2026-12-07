"""Celery application: `celery -A app.worker.celery_app:celery worker` / `... beat`."""

from functools import lru_cache

from celery import Celery

from app.config import Settings

settings = Settings.from_env()
celery = Celery("flowpilot", broker=settings.redis_url)
celery.conf.update(
    task_ignore_result=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_serializer="json",
    accept_content=["json"],
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600, "socket_timeout": 5, "socket_connect_timeout": 5},
    beat_schedule={"flowpilot-tick": {"task": "flowpilot.tick", "schedule": 15.0}},
)


@lru_cache
def container():
    from app.container import build_container

    return build_container(settings)


@celery.task(name="flowpilot.run_execution")
def run_execution(execution_id: str) -> None:
    # Step retries and timeouts are handled by the engine, so Celery itself does not retry.
    container().orchestrator.run(execution_id)


@celery.task(name="flowpilot.tick")
def tick() -> None:
    container().scheduler.tick()
