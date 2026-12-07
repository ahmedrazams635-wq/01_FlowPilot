import pytest

from app.domain.workflow import parse_definition, topological_order
from app.errors import Forbidden, NotFound, ValidationFailed
from tests.conftest import edge, node, note

SIMPLE = {"nodes": [note("a")]}


@pytest.mark.parametrize(
    "definition, fragment",
    [
        ({"nodes": []}, "nodes"),
        ({"nodes": [note("a"), note("a")]}, "duplicate node id"),
        ({"nodes": [node("a", "nope", {})]}, "unknown type"),
        ({"nodes": [node("a", "notification", {"message": "x"})]}, "recipient"),
        ({"nodes": [note("a")], "edges": [edge("a", "zz")]}, "unknown node"),
        ({"nodes": [note("a"), note("b")], "edges": [edge("a", "b", "true")]}, "no branch label"),
        (
            {
                "nodes": [node("c", "condition", {"all": [{"left": 1, "op": "eq", "right": 1}]}), note("b")],
                "edges": [edge("c", "b")],
            },
            "expected false/true",
        ),
        ({"nodes": [note("a", "{{nodes.b.output.x}}"), note("b")]}, "upstream"),
        ({"nodes": [note("a", "{{secrets.KEY}}")]}, "secrets may only"),
        ({"nodes": [note("a")], "triggers": [{"type": "schedule", "cron": "99 * * * *"}]}, "cron"),
    ],
)
def test_invalid_definitions_are_rejected(definition, fragment):
    with pytest.raises(ValidationFailed) as info:
        parse_definition(definition)
    assert fragment in " ".join(info.value.details)


def test_cycle_is_rejected():
    with pytest.raises(ValidationFailed, match="cycle"):
        parse_definition({"nodes": [note("a"), note("b")], "edges": [edge("a", "b"), edge("b", "a")]})


def test_execution_order_follows_dependencies_not_list_order():
    definition = parse_definition(
        {"nodes": [note("c"), note("b"), note("a")], "edges": [edge("a", "b"), edge("b", "c")]}
    )
    assert topological_order(definition) == ["a", "b", "c"]


def test_crud_versions_duplicate_and_soft_delete(env):
    app, users, _ = env
    editor = users["editor"]
    workflow, secret = app.workflows.create(editor, "One", SIMPLE)
    assert secret and "webhook_secret" not in str(workflow)
    renamed = app.workflows.update(editor, workflow["id"], name="Two", definition=SIMPLE)
    assert renamed["current_version"] == 1  # unchanged definition: no new version
    changed = app.workflows.update(editor, workflow["id"], definition={"nodes": [note("b")]})
    assert changed["current_version"] == 2
    assert [v["version"] for v in app.workflows.versions(editor, workflow["id"])] == [2, 1]
    copy, other_secret = app.workflows.duplicate(editor, workflow["id"])
    assert copy["id"] != workflow["id"] and other_secret != secret and not copy["is_active"]
    assert app.workflows.set_active(editor, workflow["id"], True)["is_active"]
    assert not app.workflows.set_active(editor, workflow["id"], False)["is_active"]
    app.workflows.delete(editor, workflow["id"])
    with pytest.raises(NotFound):
        app.workflows.get(editor, workflow["id"])


def test_execution_keeps_the_version_it_started_with(env):
    app, users, _ = env
    definition = {"nodes": [node("gate", "approval", {"title": "ok?"}), note("old")], "edges": [edge("gate", "old")]}
    workflow, _ = app.workflows.create(users["editor"], "v", definition)
    execution, _ = app.executions.run_manual(users["editor"], workflow["id"], {})
    app.workflows.update(users["editor"], workflow["id"], definition={"nodes": [note("new")]})
    app.approvals.decide(users["approver"], app.approvals.list(users["approver"])[0]["id"], "approved")
    result = app.executions.get(users["editor"], execution["id"])
    assert result["version"] == 1 and {s["node_id"] for s in result["steps"]} == {"gate", "old"}


def test_viewer_cannot_write(env):
    app, users, _ = env
    with pytest.raises(Forbidden):
        app.workflows.create(users["viewer"], "x", SIMPLE)


def test_deleting_a_workflow_cancels_paused_runs(env):
    app, users, _ = env
    workflow, _ = app.workflows.create(users["editor"], "x", {"nodes": [node("g", "approval", {"title": "t"})]})
    execution, _ = app.executions.run_manual(users["editor"], workflow["id"], {})
    app.workflows.delete(users["editor"], workflow["id"])
    assert app.executions.get(users["editor"], execution["id"])["status"] == "cancelled"
    assert app.approvals.list(users["admin"]) == []
