"""Tests needing real third-party services; skipped when unavailable."""

import os

import pytest

from tests.conftest import edge, make_app, make_settings, node, note, run


def test_langgraph_orchestrator_matches_local_behaviour():
    pytest.importorskip("langgraph")
    app, users, _ = make_app(settings=make_settings(orchestrator="langgraph"))
    result = run(
        app,
        users["editor"],
        {
            "nodes": [node("s", "ai_summarize", {"text": "hello"}), node("g", "approval", {"title": "ok"}), note("n")],
            "edges": [edge("s", "g"), edge("g", "n")],
        },
    )
    assert result["status"] == "awaiting_approval" and result["orchestrator"] == "langgraph"
    app.approvals.decide(users["admin"], app.approvals.list(users["admin"])[0]["id"], "approved")
    assert app.executions.get(users["admin"], result["id"])["status"] == "succeeded"


def test_sql_store_end_to_end():
    """Needs sqlalchemy, psycopg and TEST_DATABASE_URL pointing at an EMPTY migrated database."""
    pytest.importorskip("sqlalchemy")
    pytest.importorskip("psycopg")
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    from app.container import build_container
    from app.store.sql import SqlStore
    from app.worker.dispatch import RecordingDispatcher

    dispatcher = RecordingDispatcher()
    dispatcher.auto_run = True
    app = build_container(make_settings(), SqlStore(url), dispatcher=dispatcher)
    admin = app.auth.create_user(f"it-{os.urandom(4).hex()}@example.com", "integration-pass", "admin")
    workflow, _ = app.workflows.create(
        admin, "it", {"nodes": [node("g", "approval", {"title": "t"}), note("n")], "edges": [edge("g", "n")]}
    )
    first, created = app.executions.run_manual(admin, workflow["id"], {}, "same")
    _, again = app.executions.run_manual(admin, workflow["id"], {}, "same")
    assert created and not again
    approval = app.store.first("approvals", {"execution_id": first["id"]})
    app.approvals.decide(admin, approval["id"], "approved")
    assert app.executions.get(admin, first["id"])["status"] == "succeeded"
