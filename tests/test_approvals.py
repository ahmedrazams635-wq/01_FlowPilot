import pytest

from app.errors import Conflict, Forbidden
from tests.conftest import edge, node, note, run, statuses


def definition(rejected_path=False, **config):
    nodes = [node("gate", "approval", {"title": "Send to {{trigger.who}}?", **config}), note("yes")]
    edges = [edge("gate", "yes")]
    if rejected_path:
        nodes.append(note("no"))
        edges.append(edge("gate", "no", "rejected"))
    return {"nodes": nodes, "edges": edges}


def pending(app, users):
    return app.approvals.list(users["approver"])[0]


def test_pause_then_approve_resumes_and_is_audited(env):
    app, users, _ = env
    result = run(app, users["editor"], definition(), {"who": "Sam"})
    assert result["status"] == "awaiting_approval" and app.store.find("notifications") == []
    approval = pending(app, users)
    assert approval["title"] == "Send to Sam?"
    decided = app.approvals.decide(users["approver"], approval["id"], "approved", "looks fine")
    assert decided["decided_by"] == users["approver"]["id"] and decided["decided_at"]
    assert app.executions.get(users["viewer"], result["id"])["status"] == "succeeded"
    assert "approval.approved" in [e["action"] for e in app.store.find("audit_events")]
    with pytest.raises(Conflict):
        app.approvals.decide(users["approver"], approval["id"], "rejected")
    assert len(app.store.find("notifications")) == 1


@pytest.mark.parametrize("with_path, status", [(False, "rejected"), (True, "succeeded")])
def test_rejection_terminates_or_follows_rejected_branch(env, with_path, status):
    app, users, _ = env
    result = run(app, users["editor"], definition(with_path), {"who": "Sam"})
    app.approvals.decide(users["approver"], pending(app, users)["id"], "rejected")
    final = app.executions.get(users["editor"], result["id"])
    assert final["status"] == status and statuses(final).get("yes") != "succeeded"
    assert len(app.store.find("notifications")) == (1 if with_path else 0)


@pytest.mark.parametrize("role, required", [("viewer", "approver"), ("approver", "admin"), ("editor", "approver")])
def test_unauthorized_decisions(env, role, required):
    app, users, _ = env
    run(app, users["editor"], definition(approver_role=required), {"who": "x"})
    with pytest.raises(Forbidden):
        app.approvals.decide(users[role], pending(app, users)["id"], "approved")


def test_expiry(env):
    app, users, clock = env
    result = run(app, users["editor"], definition(expires_in_seconds=60), {"who": "x"})
    approval = pending(app, users)
    clock.advance(seconds=61)
    with pytest.raises(Conflict, match="expired"):
        app.approvals.decide(users["approver"], approval["id"], "approved")
    assert app.scheduler.tick()["expired"] == 1
    assert app.executions.get(users["editor"], result["id"])["status"] == "rejected"


def test_decision_rolls_back_if_execution_moved_on(env):
    app, users, _ = env
    result = run(app, users["editor"], definition(), {"who": "x"})
    approval = pending(app, users)
    app.store.update("executions", result["id"], {"cancel_requested": True})
    with pytest.raises(Conflict):
        app.approvals.decide(users["approver"], approval["id"], "approved")
    assert app.store.get("approvals", approval["id"])["status"] == "pending"
