import json
from datetime import UTC, datetime

import pytest

from app.core import cron
from app.core.security import sign_webhook
from app.errors import AuthError, Conflict, NotFound, ValidationFailed
from tests.conftest import note

HOOKED = {"nodes": [note("a")], "triggers": [{"type": "webhook"}, {"type": "event", "event_type": "x.created"}]}


@pytest.fixture
def hook(env):
    app, users, clock = env
    workflow, secret = app.workflows.create(users["editor"], "hook", HOOKED)
    app.workflows.set_active(users["editor"], workflow["id"], True)
    token = workflow["webhook_path"].rsplit("/", 1)[1]

    def send(payload, key=None, body=None, signature=None, offset=0):
        body = body if body is not None else json.dumps(payload).encode()
        timestamp = str(int(clock.now().timestamp()) + offset)
        signature = signature or sign_webhook(secret, timestamp, key or "", body)
        return app.triggers.webhook(token, body, timestamp, signature, key)

    return app, users, workflow, send


def test_idempotency_key_prevents_duplicates(hook):
    app, _, _, send = hook
    first, created = send({"n": 1}, "abc")
    second, created_again = send({"n": 1}, "abc")
    assert created and not created_again and first["execution_id"] == second["execution_id"]
    assert len(app.store.find("executions")) == 1 and len(app.store.find("notifications")) == 1
    with pytest.raises(Conflict):
        send({"n": 2}, "abc")


def test_identical_body_without_key_is_deduplicated(hook):
    app, _, _, send = hook
    send({"n": 1})
    assert not send({"n": 1}, offset=5)[1]
    assert send({"n": 2})[1]


def test_signature_and_timestamp_are_enforced(hook):
    _, _, _, send = hook
    with pytest.raises(AuthError, match="signature"):
        send({}, signature="sha256=bad")
    with pytest.raises(AuthError, match="window"):
        send({}, offset=-1000)
    with pytest.raises(ValidationFailed):
        send(None, body=b"not json")
    with pytest.raises(ValidationFailed):
        send(None, body=b"[1,2]")


def test_inactive_webhook_is_not_found(hook):
    app, users, workflow, send = hook
    app.workflows.set_active(users["editor"], workflow["id"], False)
    with pytest.raises(NotFound):
        send({})


def test_event_trigger_with_deduplication(hook):
    app, users, _, _ = hook
    first = app.triggers.emit_event(users["editor"], "x.created", {}, "evt-1")
    again = app.triggers.emit_event(users["editor"], "x.created", {}, "evt-1")
    assert first[0]["created"] and not again[0]["created"]
    assert app.triggers.emit_event(users["editor"], "other", {}) == []


def test_schedule_fires_once_per_slot(env):
    app, users, clock = env
    workflow, _ = app.workflows.create(
        users["editor"], "s", {"nodes": [note("a")], "triggers": [{"type": "schedule", "interval_seconds": 300}]}
    )
    app.workflows.set_active(users["editor"], workflow["id"], True)
    assert app.scheduler.tick()["scheduled"] == 0
    clock.advance(seconds=3000)  # many missed slots collapse into one run
    assert app.scheduler.tick()["scheduled"] == 1
    assert app.scheduler.tick()["scheduled"] == 0
    app.workflows.set_active(users["editor"], workflow["id"], False)
    assert app.store.find("schedules") == []


@pytest.mark.parametrize(
    "expression, expected",
    [
        ("*/15 * * * *", datetime(2026, 1, 15, 12, 15)),
        ("0 9 * * *", datetime(2026, 1, 16, 9, 0)),
        ("30 8 * * 1", datetime(2026, 1, 19, 8, 30)),
        ("0 0 1 3 *", datetime(2026, 3, 1, 0, 0)),
    ],
)
def test_cron(expression, expected):
    start = datetime(2026, 1, 15, 12, 0, tzinfo=UTC)
    assert cron.next_run(expression, start) == expected.replace(tzinfo=UTC)
