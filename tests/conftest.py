import json
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from cryptography.fernet import Fernet

from app.ai.base import LLMError, LLMProvider
from app.ai.mock import MockProvider
from app.config import Settings
from app.container import build_container
from app.core.safe_http import SafeHttpClient
from app.store.memory import MemoryStore
from app.worker.dispatch import RecordingDispatcher

PASSWORD = "correct-horse-battery"  # test-only value


class FakeClock:
    def __init__(self):
        self.value = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)

    def now(self):
        return self.value

    def advance(self, **kwargs):
        self.value += timedelta(**kwargs)


class FlakyProvider(LLMProvider):
    """Mock provider that fails the first `failures` calls."""

    name, model, is_mock = "mock", "flaky", True

    def __init__(self, failures=0, retryable=True, text=None):
        self.failures, self.retryable, self.text, self.calls = failures, retryable, text, 0

    def complete(self, request):
        self.calls += 1
        if self.calls <= self.failures:
            raise LLMError("temporary outage", retryable=self.retryable)
        response = MockProvider().complete(request)
        if self.text is not None:
            response.text = self.text
        return response


def make_settings(**overrides):
    values = {
        "secret_key": "t" * 40,
        "encryption_key": Fernet.generate_key().decode(),
        "execution_mode": "inline",
        "orchestrator": "local",
        **overrides,
    }
    return Settings(**values)


def make_app(**kwargs):
    clock = FakeClock()
    dispatcher = RecordingDispatcher()
    dispatcher.auto_run = True
    settings = kwargs.pop("settings", None) or make_settings()
    app = build_container(settings, MemoryStore(), clock=clock, dispatcher=dispatcher, **kwargs)
    users = {
        role: app.auth.create_user(f"{role}@example.com", PASSWORD, role)
        for role in ("admin", "editor", "approver", "viewer")
    }
    return app, users, clock


@pytest.fixture
def env():
    return make_app()


def node(node_id, kind, config, **extra):
    return {"id": node_id, "type": kind, "config": config, **extra}


def edge(source, target, branch=None):
    return {"source": source, "target": target, "branch": branch}


def note(node_id, message="hi"):
    return node(node_id, "notification", {"recipient": "ops", "message": message})


def run(app, user, definition, payload=None):
    workflow, _ = app.workflows.create(user, "test", definition)
    execution, _ = app.executions.run_manual(user, workflow["id"], payload or {})
    return app.executions.get(user, execution["id"])


def statuses(execution):
    return {s["node_id"]: s["status"] for s in execution["steps"]}


class _Handler(BaseHTTPRequestHandler):
    def _serve(self):
        length = int(self.headers.get("content-length", 0))
        self.server.requests.append({"path": self.path, "headers": dict(self.headers), "body": self.rfile.read(length)})
        status, body, headers = self.server.responses.pop(0) if self.server.responses else (200, {"ok": True}, {})
        data = body if isinstance(body, bytes) else json.dumps(body).encode()
        self.send_response(status)
        for key, value in headers.items():
            self.send_header(key, value)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    do_GET = do_POST = _serve

    def log_message(self, *args):
        pass


@pytest.fixture
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
    httpd.requests, httpd.responses = [], []
    httpd.host = f"127.0.0.1:{httpd.server_address[1]}"
    httpd.url = f"http://{httpd.host}"
    httpd.client = SafeHttpClient([httpd.host])
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield httpd
    httpd.shutdown()
    httpd.server_close()
