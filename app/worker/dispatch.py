"""How executions are handed to workers. A lost message is recovered by the scheduler tick."""

import logging

log = logging.getLogger("flowpilot.dispatch")


class RecordingDispatcher:
    """In-process dispatch for inline mode, tests and the demo.

    `auto_run` executes immediately in the calling thread; otherwise ids queue until `drain`.
    """

    def __init__(self):
        self.queue: list[str] = []
        self.orchestrator = None
        self.auto_run = False

    def dispatch(self, execution_id: str, countdown: float = 0) -> None:
        if countdown > 0:
            return  # the scheduler tick resumes delayed work
        if self.auto_run:
            self.orchestrator.run(execution_id)
        else:
            self.queue.append(execution_id)

    def drain(self) -> None:
        while self.queue:
            self.orchestrator.run(self.queue.pop(0))


class CeleryDispatcher:
    def __init__(self, app):
        self.app = app

    def dispatch(self, execution_id: str, countdown: float = 0) -> None:
        try:
            self.app.send_task("flowpilot.run_execution", args=[execution_id], countdown=countdown or None, retry=False)
        except Exception as exc:  # broker unavailable: execution stays queued and the tick re-sends it
            log.warning("could not enqueue execution %s: %s", execution_id, type(exc).__name__)
